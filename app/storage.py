import base64
import hashlib
import hmac
import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from .config import JobError


class Local:
    def __init__(self, root):
        self.root = root / "objects"
        self.root.mkdir(exist_ok=True, parents=True)

    def ticket(self, job):
        return {"method": "PUT", "url": f"/api/jobs/{job['id']}/upload"}

    def inspect(self, key):
        p = self.root / key
        if not p.exists():
            raise JobError("UPLOAD_MISSING", 409)
        return p.stat().st_size, ""

    def fetch(self, key, target, version):
        shutil.copyfile(self.root / key, target)

    def put(self, key, source):
        target = self.root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)

    def delete(self, key):
        (self.root / key).unlink(missing_ok=True)

    def clear(self, jid):
        directory = self.root / jid
        if directory.exists():
            shutil.rmtree(directory)


def signed_post(creds, region, bucket, key, size, now):
    day = now.strftime("%Y%m%d")
    scope = f"{day}/{region}/oss/aliyun_v4_request"
    fields = {
        "key": key,
        "x-oss-signature-version": "OSS4-HMAC-SHA256",
        "x-oss-credential": f"{creds.get_access_key_id()}/{scope}",
        "x-oss-date": now.strftime("%Y%m%dT%H%M%SZ"),
        "x-oss-forbid-overwrite": "true",
        "success_action_status": "200",
    }
    token = creds.get_security_token()
    if token:
        fields["x-oss-security-token"] = token
    conditions = [{"bucket": bucket}, ["content-length-range", size, size]]
    conditions.extend({k: v} for k, v in fields.items())
    condition = {
        "expiration": (now + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "conditions": conditions,
    }
    policy = base64.b64encode(
        json.dumps(condition, separators=(",", ":")).encode()
    ).decode()
    secret = ("aliyun_v4" + creds.get_access_key_secret()).encode()
    for part in (day, region, "oss", "aliyun_v4_request"):
        secret = hmac.digest(secret, part.encode(), "sha256")
    return {
        **fields,
        "policy": policy,
        "x-oss-signature": hmac.new(
            secret, policy.encode(), hashlib.sha256
        ).hexdigest(),
    }


class Oss:
    def __init__(self):
        import oss2
        from alibabacloud_credentials.client import Client
        from alibabacloud_credentials.models import Config

        region = os.environ["SVR_OSS_REGION"]
        role = os.environ["SVR_OSS_ROLE"]
        client = Client(
            Config(type="ecs_ram_role", role_name=role, disable_imds_v1=True)
        )

        class Provider(oss2.credentials.CredentialsProvider):
            def get_credentials(self):
                c = client.get_credential()
                return oss2.credentials.Credentials(
                    c.access_key_id, c.access_key_secret, c.security_token
                )

        self.region = region
        self.name = os.environ["SVR_OSS_BUCKET"]
        self.host = os.environ["SVR_OSS_PUBLIC_ORIGIN"].rstrip("/")
        if not self.host.startswith("https://"):
            raise ValueError("SVR_OSS_PUBLIC_ORIGIN must use HTTPS")
        self.provider = Provider()
        auth = oss2.ProviderAuthV4(self.provider)
        self.internal = oss2.Bucket(
            auth,
            f"https://oss-{region}-internal.aliyuncs.com",
            self.name,
            region=region,
        )
        self.public = oss2.Bucket(
            auth, self.host, self.name, region=region, is_cname=True
        )

    def ticket(self, job):
        fields = signed_post(
            self.provider.get_credentials(),
            self.region,
            self.name,
            "jobs/" + job["id"] + "/input",
            job["size"],
            datetime.now(timezone.utc),
        )
        return {"method": "POST", "url": self.host + "/", "fields": fields}

    def inspect(self, key):
        import oss2

        try:
            head = self.internal.head_object("jobs/" + key)
        except oss2.exceptions.NoSuchKey:
            raise JobError("UPLOAD_MISSING", 409)
        return head.content_length, head.headers.get("ETag", "")

    def fetch(self, key, target, version):
        self.internal.get_object_to_file(
            "jobs/" + key, str(target), headers={"If-Match": version}
        )

    def put(self, key, source):
        self.internal.put_object_from_file("jobs/" + key, str(source))

    def delete(self, key):
        self.internal.delete_object("jobs/" + key)

    def clear(self, jid):
        import oss2

        for obj in oss2.ObjectIterator(self.internal, prefix="jobs/" + jid + "/"):
            self.internal.delete_object(obj.key)

    def url(self, key, filename, preview, lifetime):
        mode = "inline" if preview else "attachment"
        disposition = f"{mode}; filename*=UTF-8''{quote(filename, safe='')}"
        return self.public.sign_url(
            "GET",
            "jobs/" + key,
            lifetime,
            params={
                "response-content-disposition": disposition,
                "response-content-type": "audio/mpeg" if preview else "audio/wav",
            },
        )


def storage(cfg):
    if cfg.storage == "oss":
        return Oss()
    if cfg.storage == "local":
        return Local(cfg.data)
    raise ValueError("Unknown storage backend")
