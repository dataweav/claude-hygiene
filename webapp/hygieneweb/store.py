"""One small key-value interface over two databases: SQLite for local use and tests, DynamoDB when deployed.

An item is (pk, sk) -> a JSON document with a version number. put() can demand the version it replaces, which is
how every read-change-write in the app stays safe when two requests arrive together."""
import json
import sqlite3
import threading
import time


class Conflict(Exception):
    """The item changed, or already exists."""


class Item(dict):
    """The document, plus the version it was read at."""
    version = 0
    sk = ""


def _item(sk, v, data):
    i = Item(json.loads(data))
    i.version, i.sk = int(v), sk
    return i


class SqliteStore:
    def __init__(self, path=":memory:"):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.execute("CREATE TABLE IF NOT EXISTS items (pk TEXT, sk TEXT, v INTEGER, data TEXT, ttl INTEGER,"
                        " PRIMARY KEY (pk, sk))")

    def get(self, pk, sk):
        with self.lock:
            r = self.db.execute("SELECT v, data, ttl FROM items WHERE pk=? AND sk=?", (pk, sk)).fetchone()
        return None if r is None or (r[2] and r[2] <= time.time()) else _item(sk, r[0], r[1])

    def put(self, pk, sk, data, version=None, ttl=0):
        """version None: write always. 0: only if absent. n: only if the stored version is n."""
        text = json.dumps(data, separators=(",", ":"))
        with self.lock:
            if version is None:
                self.db.execute("INSERT INTO items VALUES (?,?,1,?,?) ON CONFLICT (pk, sk) DO UPDATE SET "
                                "v=v+1, data=excluded.data, ttl=excluded.ttl", (pk, sk, text, ttl))
            elif version == 0:
                n = self.db.execute("INSERT INTO items VALUES (?,?,1,?,?) ON CONFLICT (pk, sk) DO UPDATE SET "
                                    "v=v+1, data=excluded.data, ttl=excluded.ttl WHERE items.ttl > 0 AND "
                                    "items.ttl <= ?", (pk, sk, text, ttl, int(time.time()))).rowcount
                if not n:
                    raise Conflict()
            else:
                n = self.db.execute("UPDATE items SET v=v+1, data=?, ttl=? WHERE pk=? AND sk=? AND v=?",
                                    (text, ttl, pk, sk, version)).rowcount
                if not n:
                    raise Conflict()

    def delete(self, pk, sk):
        """True if there was a live item to delete: exactly one of several callers gets True."""
        with self.lock:
            r = self.db.execute("DELETE FROM items WHERE pk=? AND sk=? RETURNING ttl", (pk, sk)).fetchone()
        return bool(r) and not (r[0] and r[0] <= time.time())

    def query(self, pk, lo="", hi="\uffff"):
        with self.lock:
            rows = self.db.execute("SELECT sk, v, data, ttl FROM items WHERE pk=? AND sk>=? AND sk<=? ORDER BY sk",
                                   (pk, lo or "", hi)).fetchall()
        now = time.time()
        return [_item(sk, v, d) for sk, v, d, ttl in rows if not (ttl and ttl <= now)]


class DynamoStore:
    def __init__(self, table, client=None):
        import boto3
        self.table = table
        self.c = client or boto3.client("dynamodb")

    @staticmethod
    def _dead(it):
        ttl = int(it.get("ttl", {}).get("N", "0"))
        return bool(ttl) and ttl <= time.time()  # DynamoDB removes expired items late, so check here too

    def get(self, pk, sk):
        it = self.c.get_item(TableName=self.table, Key={"pk": {"S": pk}, "sk": {"S": sk}},
                             ConsistentRead=True).get("Item")
        return None if not it or self._dead(it) else _item(sk, it["v"]["N"], it["data"]["S"])

    def put(self, pk, sk, data, version=None, ttl=0):
        text = json.dumps(data, separators=(",", ":"))
        values = {":d": {"S": text}, ":one": {"N": "1"}, ":zero": {"N": "0"}}
        names = {"#d": "data", "#t": "ttl", "#v": "v"}
        expr = "SET #d = :d, #v = if_not_exists(#v, :zero) + :one"
        if ttl:
            expr += ", #t = :t"
            values[":t"] = {"N": str(int(ttl))}
        else:
            expr += " REMOVE #t"
        args = {}
        if version == 0:
            args["ConditionExpression"] = "attribute_not_exists(pk) OR #t <= :now"
            values[":now"] = {"N": str(int(time.time()))}
        elif version is not None:
            args["ConditionExpression"] = "#v = :v"
            values[":v"] = {"N": str(version)}
        try:
            self.c.update_item(TableName=self.table, Key={"pk": {"S": pk}, "sk": {"S": sk}}, UpdateExpression=expr,
                               ExpressionAttributeNames=names, ExpressionAttributeValues=values, **args)
        except self.c.exceptions.ConditionalCheckFailedException:
            raise Conflict()

    def delete(self, pk, sk):
        old = self.c.delete_item(TableName=self.table, Key={"pk": {"S": pk}, "sk": {"S": sk}},
                                 ReturnValues="ALL_OLD").get("Attributes")
        return bool(old) and not self._dead(old)

    def query(self, pk, lo="", hi="\uffff"):
        out, args = [], {}
        while True:
            r = self.c.query(TableName=self.table, KeyConditionExpression="pk = :p AND sk BETWEEN :a AND :b",
                             ExpressionAttributeValues={":p": {"S": pk}, ":a": {"S": lo or " "}, ":b": {"S": hi}},
                             ConsistentRead=True, **args)
            out += [_item(i["sk"]["S"], i["v"]["N"], i["data"]["S"]) for i in r["Items"] if not self._dead(i)]
            if "LastEvaluatedKey" not in r:
                return out
            args = {"ExclusiveStartKey": r["LastEvaluatedKey"]}


def update(store, pk, sk, change, ttl=0, tries=12):
    """Read, change, write; start again when another request wrote first. change(doc) edits in place."""
    for i in range(tries):
        cur = store.get(pk, sk)
        doc = cur if cur is not None else Item()
        if change(doc) is False:
            return doc
        try:
            store.put(pk, sk, dict(doc), version=doc.version, ttl=ttl)
            return doc
        except Conflict:
            time.sleep(0.01 * (i + 1))
    raise Conflict()
