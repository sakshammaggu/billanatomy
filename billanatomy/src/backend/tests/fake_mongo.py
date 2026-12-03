"""Minimal in-memory PyMongo Async fake for offline Beanie ODM unit/CRUD tests."""

from __future__ import annotations

import copy
import re
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.results import DeleteResult, InsertOneResult, UpdateResult


def _extract_values(doc: Any, dotted_key: str) -> list[Any]:
    """Extract all values reachable via dotted path (traversing lists of subdicts)."""
    parts = dotted_key.split(".")

    def _walk(current: Any, idx: int) -> list[Any]:
        if idx == len(parts):
            return [current]
        if isinstance(current, list):
            out: list[Any] = []
            for elem in current:
                out.extend(_walk(elem, idx))
            return out
        if isinstance(current, dict):
            key = parts[idx]
            if key not in current:
                return []
            return _walk(current[key], idx + 1)
        return []

    return _walk(doc, 0)


def _matches_condition(doc: dict[str, Any], key: str, expected: Any) -> bool:
    """Evaluate a single MongoDB field condition or logical operator."""
    if key == "$or":
        return any(_matches_filter(doc, sub) for sub in expected)
    if key == "$and":
        return all(_matches_filter(doc, sub) for sub in expected)

    values = _extract_values(doc, key)
    if isinstance(expected, dict):
        for op, target in expected.items():
            if op == "$gte":
                if not any(v is not None and v >= target for v in values):
                    return False
            elif op == "$lte":
                if not any(v is not None and v <= target for v in values):
                    return False
            elif op == "$gt":
                if not any(v is not None and v > target for v in values):
                    return False
            elif op == "$lt":
                if not any(v is not None and v < target for v in values):
                    return False
            elif op == "$ne":
                if any(v == target for v in values):
                    return False
            elif op == "$in":
                targets = list(target)
                if not any(
                    any(elem in targets for elem in v) if isinstance(v, list) else v in targets
                    for v in values
                ):
                    return False
            elif op == "$nin":
                targets = list(target)
                if any(
                    any(elem in targets for elem in v) if isinstance(v, list) else v in targets
                    for v in values
                ):
                    return False
            elif op == "$type":
                if target == "string":
                    if not any(isinstance(v, str) for v in values):
                        return False
            elif op == "$regex":
                flags = re.IGNORECASE if "i" in str(expected.get("$options", "")) else 0
                regex = re.compile(target, flags)
                if not any(isinstance(v, str) and regex.search(v) for v in values):
                    return False
            elif op == "$options":
                continue
            else:
                raise NotImplementedError(f"Unsupported fake Mongo operator: {op}")
        return True

    for val in values:
        if isinstance(val, list):
            if expected in val:
                return True
        elif val == expected:
            return True
    return False


def _matches_filter(doc: dict[str, Any], filter_dict: dict[str, Any] | None) -> bool:
    """Return whether a document satisfies a MongoDB filter expression."""
    if not filter_dict:
        return True
    return all(_matches_condition(doc, key, cond) for key, cond in filter_dict.items())


def _sort_key_value(doc: dict[str, Any], key: str) -> tuple[int, Any]:
    """Produce a comparable sort key tuple handling missing/None values gracefully."""
    vals = _extract_values(doc, key)
    val = vals[0] if vals else None
    return (0, "") if val is None else (1, val)


class InMemoryAsyncCursor:
    """Async cursor mimicking PyMongo's find cursor for Beanie queries."""

    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs
        self._sort_spec: list[tuple[str, int]] = []
        self._skip = 0
        self._limit = 0

    def sort(self, key_or_list: Any, direction: int | None = None) -> InMemoryAsyncCursor:
        if isinstance(key_or_list, str):
            self._sort_spec = [(key_or_list, direction or ASCENDING)]
        else:
            self._sort_spec = list(key_or_list)
        return self

    def skip(self, count: int) -> InMemoryAsyncCursor:
        self._skip = count
        return self

    def limit(self, count: int) -> InMemoryAsyncCursor:
        self._limit = count
        return self

    def _materialized(self) -> list[dict[str, Any]]:
        rows = list(self._docs)
        for key, direction in reversed(self._sort_spec):
            rows.sort(
                key=lambda doc: _sort_key_value(doc, key),
                reverse=(direction == DESCENDING),
            )
        if self._skip:
            rows = rows[self._skip :]
        if self._limit:
            rows = rows[: self._limit]
        return [copy.deepcopy(r) for r in rows]

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        rows = self._materialized()
        return rows[:length] if length is not None else rows

    def __aiter__(self) -> InMemoryAsyncCursor:
        self._iter_rows = iter(self._materialized())
        return self

    async def __anext__(self) -> dict[str, Any]:
        try:
            return next(self._iter_rows)
        except StopIteration as exc:
            raise StopAsyncIteration from exc


class InMemoryAsyncCollection:
    """Minimal async PyMongo collection supporting Beanie ODM CRUD & unique indexes."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._docs: list[dict[str, Any]] = []
        self._indexes: dict[str, dict[str, Any]] = {
            "_id_": {"key": [("_id", ASCENDING)], "v": 2}
        }
        self._unique_specs: list[tuple[str, list[str], dict[str, Any] | None]] = []

    async def index_information(self) -> dict[str, dict[str, Any]]:
        return copy.deepcopy(self._indexes)

    async def create_indexes(self, models: list[Any], **_: Any) -> list[str]:
        created: list[str] = []
        for model in models:
            doc = model.document
            name = doc["name"]
            keys = list(doc["key"].items())
            info: dict[str, Any] = {"key": keys, "v": 2}
            if doc.get("unique"):
                info["unique"] = True
                partial = doc.get("partialFilterExpression")
                if partial is not None:
                    info["partialFilterExpression"] = partial
                spec = (name, [k for k, _ in keys], partial)
                if spec not in self._unique_specs:
                    self._unique_specs.append(spec)
            self._indexes[name] = info
            created.append(name)
        return created

    def _enforce_unique_indexes(
        self, candidate: dict[str, Any], *, ignore_id: Any = None
    ) -> None:
        for index_name, fields, partial in self._unique_specs:
            if partial is not None and not _matches_filter(candidate, partial):
                continue
            candidate_key = tuple(
                _extract_values(candidate, f)[0] if _extract_values(candidate, f) else None
                for f in fields
            )
            for existing in self._docs:
                if ignore_id is not None and existing.get("_id") == ignore_id:
                    continue
                if partial is not None and not _matches_filter(existing, partial):
                    continue
                existing_key = tuple(
                    _extract_values(existing, f)[0] if _extract_values(existing, f) else None
                    for f in fields
                )
                if candidate_key == existing_key:
                    raise DuplicateKeyError(f"E11000 duplicate key error index: {index_name}")

    async def insert_one(self, document: dict[str, Any], **_: Any) -> InsertOneResult:
        stored = copy.deepcopy(document)
        if "_id" not in stored or stored["_id"] is None:
            stored["_id"] = ObjectId()
        self._enforce_unique_indexes(stored)
        self._docs.append(stored)
        return InsertOneResult(stored["_id"], acknowledged=True)

    async def find_one(
        self, filter: dict[str, Any] | None = None, *_: Any, **__: Any
    ) -> dict[str, Any] | None:
        for doc in self._docs:
            if _matches_filter(doc, filter):
                return copy.deepcopy(doc)
        return None

    def find(
        self,
        filter: dict[str, Any] | None = None,
        *_: Any,
        sort: Any = None,
        skip: int = 0,
        limit: int = 0,
        **__: Any,
    ) -> InMemoryAsyncCursor:
        matched = [doc for doc in self._docs if _matches_filter(doc, filter)]
        cursor = InMemoryAsyncCursor(matched)
        if sort:
            cursor.sort(sort)
        if skip:
            cursor.skip(skip)
        if limit:
            cursor.limit(limit)
        return cursor

    async def count_documents(self, filter: dict[str, Any] | None = None, **_: Any) -> int:
        return sum(1 for doc in self._docs if _matches_filter(doc, filter))

    def _apply_update(self, target: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
        updated = copy.deepcopy(target)
        for op, fields in update.items():
            if op == "$set":
                for k, v in fields.items():
                    updated[k] = copy.deepcopy(v)
            elif op == "$unset":
                for k in fields:
                    updated.pop(k, None)
            elif op == "$inc":
                for k, v in fields.items():
                    updated[k] = updated.get(k, 0) + v
            else:
                raise NotImplementedError(f"Unsupported fake Mongo update operator: {op}")
        return updated

    async def find_one_and_update(
        self,
        filter: dict[str, Any],
        update: dict[str, Any],
        upsert: bool = False,
        return_document: Any = ReturnDocument.BEFORE,
        **_: Any,
    ) -> dict[str, Any] | None:
        for idx, doc in enumerate(self._docs):
            if _matches_filter(doc, filter):
                before = copy.deepcopy(doc)
                after = self._apply_update(doc, update)
                self._enforce_unique_indexes(after, ignore_id=doc["_id"])
                self._docs[idx] = after
                return copy.deepcopy(after if return_document == ReturnDocument.AFTER else before)
        if upsert:
            base: dict[str, Any] = {"_id": filter.get("_id") or ObjectId()}
            after = self._apply_update(base, update)
            self._enforce_unique_indexes(after)
            self._docs.append(after)
            return copy.deepcopy(after) if return_document == ReturnDocument.AFTER else None
        return None

    async def update_one(
        self,
        filter: dict[str, Any],
        update: dict[str, Any],
        upsert: bool = False,
        **_: Any,
    ) -> UpdateResult:
        for idx, doc in enumerate(self._docs):
            if _matches_filter(doc, filter):
                after = self._apply_update(doc, update)
                self._enforce_unique_indexes(after, ignore_id=doc["_id"])
                self._docs[idx] = after
                return UpdateResult({"n": 1, "nModified": 1, "ok": 1.0}, acknowledged=True)
        if upsert:
            base: dict[str, Any] = {"_id": filter.get("_id") or ObjectId()}
            after = self._apply_update(base, update)
            res = await self.insert_one(after)
            return UpdateResult(
                {"n": 1, "nModified": 0, "upserted": res.inserted_id, "ok": 1.0},
                acknowledged=True,
            )
        return UpdateResult({"n": 0, "nModified": 0, "ok": 1.0}, acknowledged=True)

    async def replace_one(
        self,
        filter: dict[str, Any],
        replacement: dict[str, Any],
        upsert: bool = False,
        **_: Any,
    ) -> UpdateResult:
        for idx, doc in enumerate(self._docs):
            if _matches_filter(doc, filter):
                stored = copy.deepcopy(replacement)
                stored.setdefault("_id", doc["_id"])
                self._enforce_unique_indexes(stored, ignore_id=doc["_id"])
                self._docs[idx] = stored
                return UpdateResult(
                    {"n": 1, "nModified": 1, "ok": 1.0}, acknowledged=True
                )
        if upsert:
            result = await self.insert_one(replacement)
            return UpdateResult(
                {"n": 1, "nModified": 0, "upserted": result.inserted_id, "ok": 1.0},
                acknowledged=True,
            )
        return UpdateResult({"n": 0, "nModified": 0, "ok": 1.0}, acknowledged=True)

    async def delete_one(self, filter: dict[str, Any], **_: Any) -> DeleteResult:
        for idx, doc in enumerate(self._docs):
            if _matches_filter(doc, filter):
                self._docs.pop(idx)
                return DeleteResult({"n": 1, "ok": 1.0}, acknowledged=True)
        return DeleteResult({"n": 0, "ok": 1.0}, acknowledged=True)

    async def find_one_and_delete(self, filter: dict[str, Any], **_: Any) -> dict[str, Any] | None:
        for idx, doc in enumerate(self._docs):
            if _matches_filter(doc, filter):
                return copy.deepcopy(self._docs.pop(idx))
        return None

    async def aggregate(
        self, pipeline: list[dict[str, Any]], **_: Any
    ) -> InMemoryAsyncCursor:
        rows = [copy.deepcopy(doc) for doc in self._docs]
        for stage in pipeline:
            if "$match" in stage:
                rows = [doc for doc in rows if _matches_filter(doc, stage["$match"])]
            elif "$group" in stage:
                spec = stage["$group"]
                id_expr = spec.get("_id")
                groups: dict[Any, list[dict[str, Any]]] = {}

                def _resolve_field(doc: dict[str, Any], expr: Any) -> Any:
                    if isinstance(expr, str) and expr.startswith("$"):
                        vals = _extract_values(doc, expr[1:])
                        return vals[0] if vals else None
                    if isinstance(expr, dict):
                        return tuple((k, _resolve_field(doc, v)) for k, v in expr.items())
                    return expr

                def _materialize_id(raw_key: Any) -> Any:
                    if isinstance(id_expr, dict) and isinstance(raw_key, tuple):
                        return dict(raw_key)
                    return raw_key

                for doc in rows:
                    key = _resolve_field(doc, id_expr)
                    groups.setdefault(key, []).append(doc)

                grouped_rows: list[dict[str, Any]] = []
                for key, group_docs in groups.items():
                    out: dict[str, Any] = {"_id": _materialize_id(key)}
                    for field, agg in spec.items():
                        if field == "_id":
                            continue
                        if "$sum" in agg:
                            target = agg["$sum"]
                            if isinstance(target, (int, float)):
                                out[field] = sum(target for _ in group_docs)
                            else:
                                out[field] = sum(
                                    float(_resolve_field(d, target) or 0) for d in group_docs
                                )
                        elif "$max" in agg:
                            target = agg["$max"]
                            vals = [
                                _resolve_field(d, target)
                                for d in group_docs
                                if _resolve_field(d, target) is not None
                            ]
                            out[field] = max(vals) if vals else None
                    grouped_rows.append(out)
                rows = grouped_rows
            else:
                raise NotImplementedError(f"Unsupported fake Mongo pipeline stage: {list(stage.keys())}")
        return InMemoryAsyncCursor(rows)


class _FakeAsyncClient:
    """Minimal PyMongo AsyncMongoClient stub for Beanie metadata registration."""

    def append_metadata(self, *_: Any, **__: Any) -> None:
        return None


class InMemoryAsyncDatabase:
    """Minimal async PyMongo database container compatible with Beanie `init_beanie`."""

    def __init__(self, name: str = "billanatomy_test") -> None:
        self.name = name
        self.client = _FakeAsyncClient()
        self._collections: dict[str, InMemoryAsyncCollection] = {}

    async def command(self, cmd: dict[str, Any], **_: Any) -> dict[str, Any]:
        if "buildInfo" in cmd:
            return {"version": "8.0.0", "ok": 1.0}
        return {"ok": 1.0}

    async def list_collection_names(self, **_: Any) -> list[str]:
        return list(self._collections.keys())

    def __getitem__(self, name: str) -> InMemoryAsyncCollection:
        if name not in self._collections:
            self._collections[name] = InMemoryAsyncCollection(name)
        return self._collections[name]
