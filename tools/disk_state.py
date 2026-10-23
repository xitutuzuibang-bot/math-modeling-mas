"""Disk-backed lookup tables for exact streaming audit state."""
import json

class DiskMap:
    def __init__(self, connection, table):
        if table not in ('ids', 'groups', 'features'):
            raise ValueError('unknown internal audit table')
        self.connection, self.table = connection, table
        connection.execute(f'CREATE TABLE {table}(key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID')
    def key(self, value): return json.dumps(value, ensure_ascii=False)
    def __contains__(self, key):
        return self.connection.execute(f'SELECT 1 FROM {self.table} WHERE key=?', (self.key(key),)).fetchone() is not None
    def __getitem__(self, key):
        row = self.connection.execute(f'SELECT value FROM {self.table} WHERE key=?', (self.key(key),)).fetchone()
        if row is None: raise KeyError(key)
        return json.loads(row[0])
    def __setitem__(self, key, value):
        self.connection.execute(f'INSERT OR REPLACE INTO {self.table} VALUES (?,?)', (self.key(key), json.dumps(value)))
    def add(self, key): self[key] = True

class TimeBounds(list):
    def append(self, value):
        if not self: super().extend([value, value])
        else: self[0], self[1] = min(self[0], value), max(self[1], value)
