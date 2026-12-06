"""DynamoDB data access layer using boto3 resource interface."""

from __future__ import annotations

from typing import Any

import boto3
from boto3.dynamodb.conditions import Attr, Key

from shared.models import ProjectItem, Subscriber, utc_now_iso


class ProjectsRepository:
    def __init__(self, table_name: str, dynamodb_resource: Any | None = None) -> None:
        self._resource = dynamodb_resource or boto3.resource("dynamodb")
        self._table = self._resource.Table(table_name)

    def is_source_baselined(self, source_id: str) -> bool:
        response = self._table.get_item(
            Key={"pk": f"META#{source_id}", "sk": "STATE"},
            ProjectionExpression="baselined",
        )
        item = response.get("Item")
        return bool(item and item.get("baselined"))

    def mark_source_state(
        self,
        source_id: str,
        *,
        baselined: bool,
        item_count: int,
        last_error: str = "",
    ) -> None:
        self._table.put_item(
            Item={
                "pk": f"META#{source_id}",
                "sk": "STATE",
                "source_id": source_id,
                "baselined": baselined,
                "last_item_count": item_count,
                "last_error": last_error,
                "last_checked_at": utc_now_iso(),
            }
        )

    def get_existing_keys(self, source_id: str) -> set[str]:
        keys: set[str] = set()
        client = self._resource.meta.client
        paginator = client.get_paginator("query")
        for page in paginator.paginate(
            TableName=self._table.name,
            KeyConditionExpression="pk = :pk",
            ExpressionAttributeValues={":pk": source_id},
            ProjectionExpression="sk",
        ):
            for item in page.get("Items", []):
                keys.add(str(item["sk"]))
        return keys

    def put_project_if_new(self, project: ProjectItem) -> bool:
        try:
            self._table.put_item(
                Item=project.to_dynamo_item(),
                ConditionExpression=Attr("pk").not_exists() & Attr("sk").not_exists(),
            )
            return True
        except self._table.meta.client.exceptions.ConditionalCheckFailedException:
            return False

    def put_project_overwrite(self, project: ProjectItem) -> None:
        self._table.put_item(Item=project.to_dynamo_item())

    def batch_put_projects(self, projects: list[ProjectItem]) -> None:
        with self._table.batch_writer() as batch:
            for project in projects:
                batch.put_item(Item=project.to_dynamo_item())

    def get_projects_by_keys(self, keys: list[dict[str, str]]) -> list[ProjectItem]:
        if not keys:
            return []
        results: list[ProjectItem] = []
        # DynamoDB BatchGetItem supports up to 100 keys per request.
        for start in range(0, len(keys), 100):
            chunk = keys[start : start + 100]
            response = self._resource.batch_get_item(
                RequestItems={self._table.name: {"Keys": chunk}}
            )
            for item in response.get("Responses", {}).get(self._table.name, []):
                results.append(ProjectItem.from_dynamo_item(item))
        return results

    def list_recent_projects(self, limit: int = 10) -> list[ProjectItem]:
        response = self._table.query(
            IndexName="GSI1",
            KeyConditionExpression=Key("gsi1pk").eq("PROJECT"),
            ScanIndexForward=False,
            Limit=limit,
        )
        return [ProjectItem.from_dynamo_item(item) for item in response.get("Items", [])]


class SubscribersRepository:
    def __init__(self, table_name: str, dynamodb_resource: Any | None = None) -> None:
        self._resource = dynamodb_resource or boto3.resource("dynamodb")
        self._table = self._resource.Table(table_name)

    def get_subscriber(self, email: str) -> Subscriber | None:
        response = self._table.get_item(Key={"email": email.strip().lower()})
        item = response.get("Item")
        if not item:
            return None
        return Subscriber.from_dynamo_item(item)

    def list_active_subscribers(self) -> list[Subscriber]:
        subscribers: list[Subscriber] = []
        client = self._resource.meta.client
        paginator = client.get_paginator("scan")
        for page in paginator.paginate(
            TableName=self._table.name,
            FilterExpression="active = :active",
            ExpressionAttributeValues={":active": True},
        ):
            for item in page.get("Items", []):
                subscribers.append(Subscriber.from_dynamo_item(item))
        return subscribers

    def upsert_subscriber(self, subscriber: Subscriber) -> None:
        self._table.put_item(Item=subscriber.to_dynamo_item())
