"""Deploy the web app to AWS: one Lambda function with a public address, and one DynamoDB table.

  python3 webapp/deploy.py                       create it, or update the code of the one that is there
  python3 webapp/deploy.py --new-admin-link      also print a new link for the first admin
  python3 webapp/deploy.py --base-url https://…  use your own domain in links and cookies

Needs boto3 and AWS credentials. Safe to run again: it never replaces the table or the data in it.
"""
import argparse
import hashlib
import io
import json
import os
import secrets
import sys
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PLUGIN = os.path.join(REPO, "usage-tracking", "plugins", "usage-tracking")
RUNTIME = "python3.12"


def bundle():
    """The app, plus shared/: copies of the checks and the plugin scripts that it serves and imports."""
    files = {}
    for sub in ("hygieneweb", os.path.join("hygieneweb", "static"), "client"):
        for name in sorted(os.listdir(os.path.join(HERE, sub))):
            if name.endswith((".py", ".css", ".js", ".txt")):
                files[sub + "/" + name] = os.path.join(HERE, sub, name)
    scripts = os.path.join(PLUGIN, "scripts")
    for name in sorted(os.listdir(scripts)):
        if name.endswith((".py", ".sh")):
            files["shared/" + name] = os.path.join(scripts, name)
    files["shared/hooks.json"] = os.path.join(PLUGIN, "hooks", "hooks.json")
    files["shared/hygiene_check.py"] = os.path.join(REPO, "hygiene_check.py")
    for name in sorted(os.listdir(os.path.join(REPO, "rolepack"))):  # the guides show the prompts in these
        if name.endswith(".md"):
            files["shared/rolepack/" + name] = os.path.join(REPO, "rolepack", name)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, path in files.items():
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))  # the same code gives the same bundle
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            with open(path, "rb") as f:
                z.writestr(info, f.read())
    return out.getvalue()


def say(text):
    print(text, flush=True)


def ensure_table(db, name):
    try:
        db.describe_table(TableName=name)
        say("table %s: there already" % name)
    except db.exceptions.ResourceNotFoundException:
        db.create_table(TableName=name, BillingMode="PAY_PER_REQUEST", DeletionProtectionEnabled=True,
                        AttributeDefinitions=[{"AttributeName": k, "AttributeType": "S"} for k in ("pk", "sk")],
                        KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"},
                                   {"AttributeName": "sk", "KeyType": "RANGE"}])
        say("table %s: created" % name)
    db.get_waiter("table_exists").wait(TableName=name)
    ttl = db.describe_time_to_live(TableName=name)["TimeToLiveDescription"]["TimeToLiveStatus"]
    if ttl == "DISABLED":
        db.update_time_to_live(TableName=name, TimeToLiveSpecification={"Enabled": True, "AttributeName": "ttl"})
    for i in range(20):  # a new table refuses this for a few seconds
        try:
            db.update_continuous_backups(TableName=name, PointInTimeRecoverySpecification={
                "PointInTimeRecoveryEnabled": True})
            break
        except db.exceptions.ContinuousBackupsUnavailableException:
            time.sleep(3)
    else:
        raise SystemExit("backups could not be switched on for %s; run this again" % name)
    return db.describe_table(TableName=name)["Table"]["TableArn"]


def ensure_role(iam, name, table_arn, log_arn):
    trust = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "sts:AssumeRole",
                                                     "Principal": {"Service": "lambda.amazonaws.com"}}]}
    try:
        arn = iam.get_role(RoleName=name)["Role"]["Arn"]
    except iam.exceptions.NoSuchEntityException:
        arn = iam.create_role(RoleName=name, AssumeRolePolicyDocument=json.dumps(trust),
                              Description="Claude Hygiene web app: its own table and its own log")["Role"]["Arn"]
        say("role %s: created" % name)
    iam.put_role_policy(RoleName=name, PolicyName="app", PolicyDocument=json.dumps({
        "Version": "2012-10-17", "Statement": [
            {"Effect": "Allow", "Resource": table_arn, "Action": [
                "dynamodb:GetItem", "dynamodb:Query", "dynamodb:UpdateItem", "dynamodb:DeleteItem"]},
            {"Effect": "Allow", "Resource": log_arn + ":*", "Action": [
                "logs:CreateLogStream", "logs:PutLogEvents"]}]}))
    return arn


def ensure_function(lam, name, role, code, env):
    wait = lam.get_waiter("function_updated_v2")
    try:
        old = lam.get_function_configuration(FunctionName=name)
    except lam.exceptions.ResourceNotFoundException:
        for i in range(12):  # a new role takes some seconds to work
            try:
                lam.create_function(FunctionName=name, Runtime=RUNTIME, Role=role, Code={"ZipFile": code},
                                    Handler="hygieneweb.app.lambda_handler", MemorySize=1024, Timeout=20,
                                    Architectures=["arm64"], Environment={"Variables": env})
                break
            except lam.exceptions.InvalidParameterValueException as e:
                if "assume" not in str(e) or i == 11:
                    raise
                time.sleep(5)
        lam.get_waiter("function_active_v2").wait(FunctionName=name)
        say("function %s: created" % name)
        return
    lam.update_function_code(FunctionName=name, ZipFile=code)
    wait.wait(FunctionName=name)
    merged = dict(old.get("Environment", {}).get("Variables", {}), **env)
    lam.update_function_configuration(FunctionName=name, Environment={"Variables": merged})
    wait.wait(FunctionName=name)
    say("function %s: updated" % name)


def ensure_url(lam, name):
    try:
        url = lam.get_function_url_config(FunctionName=name)["FunctionUrl"]
    except lam.exceptions.ResourceNotFoundException:
        url = lam.create_function_url_config(FunctionName=name, AuthType="NONE")["FunctionUrl"]
    # A public address needs both statements. The app does its own sign-in.
    for sid, action, extra in (("public-url", "lambda:InvokeFunctionUrl", {"FunctionUrlAuthType": "NONE"}),
                               ("public-invoke", "lambda:InvokeFunction", {"InvokedViaFunctionUrl": True})):
        try:
            lam.add_permission(FunctionName=name, StatementId=sid, Action=action, Principal="*", **extra)
        except lam.exceptions.ResourceConflictException:
            pass
    return url.rstrip("/")


def main():
    p = argparse.ArgumentParser(description="Deploy the Claude Hygiene web app to AWS.")
    p.add_argument("--name", default="claude-hygiene")
    p.add_argument("--region")
    p.add_argument("--base-url", help="your own https address, when a domain points at the function")
    p.add_argument("--new-admin-link", action="store_true")
    a = p.parse_args()
    import boto3
    s = boto3.session.Session(region_name=a.region)
    lam, db, logs = s.client("lambda"), s.client("dynamodb"), s.client("logs")
    account = s.client("sts").get_caller_identity()["Account"]
    group = "/aws/lambda/" + a.name
    log_arn = "arn:aws:logs:%s:%s:log-group:%s" % (s.region_name, account, group)

    table_arn = ensure_table(db, a.name)
    try:
        logs.create_log_group(logGroupName=group)
    except logs.exceptions.ResourceAlreadyExistsException:
        pass
    logs.put_retention_policy(logGroupName=group, retentionInDays=30)
    role = ensure_role(s.client("iam"), a.name + "-lambda", table_arn, log_arn)

    try:
        now = lam.get_function_configuration(FunctionName=a.name).get("Environment", {}).get("Variables", {})
    except lam.exceptions.ResourceNotFoundException:
        now = {}
    env, token = {"TABLE": a.name, "BASE_URL": a.base_url or now.get("BASE_URL") or "https://pending.invalid"}, None
    if a.new_admin_link or not now.get("BOOTSTRAP_HASH"):
        token = secrets.token_urlsafe(32)
        env["BOOTSTRAP_HASH"] = hashlib.sha256(token.encode("utf-8")).hexdigest()
    ensure_function(lam, a.name, role, bundle(), env)
    url = ensure_url(lam, a.name)
    if env["BASE_URL"] == "https://pending.invalid":
        env["BASE_URL"] = url
        lam.update_function_configuration(FunctionName=a.name, Environment={"Variables": dict(now, **env)})
        lam.get_waiter("function_updated_v2").wait(FunctionName=a.name)

    for i in range(20):
        try:
            with urllib.request.urlopen(url + "/api/v1/health", timeout=20) as r:
                if json.load(r).get("ok"):
                    break
        except Exception as e:
            why = e
        time.sleep(3)
    else:
        sys.exit("deployed, but %s/api/v1/health does not answer: %s" % (url, why))
    say("\nLive: %s" % env["BASE_URL"])
    if token:
        say("First admin (works until an admin exists; treat it like a password):\n%s/start/%s"
            % (env["BASE_URL"], token))


if __name__ == "__main__":
    main()
