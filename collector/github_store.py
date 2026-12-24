"""Atomic Git Data commits into a verified private vault; never force-push."""
import base64
import json
import re
from .domain import canonical, require
from .transport import request_json, MAX_BYTES, SourceFailure


class GitHubStore:
    def __init__(self, repository, token, http=request_json):
        require(isinstance(repository, str) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository),
                "invalid_vault_repository")
        require(bool(token), "vault_credentials_missing")
        self.repository, self.token, self.http = repository, token, http
        self.root = "https://api.github.com/repos/" + repository
        self.head = self.tree = None

    def api(self, path="", method="GET", body=None):
        return self.http(self.root + path, method=method, body=body,
                         headers={"Authorization": "Bearer " + self.token,
                                  "X-GitHub-Api-Version": "2022-11-28"},
                         allowed_hosts=("api.github.com",))

    def open(self):
        metadata = self.api()
        require(metadata.get("private") is True and metadata.get("visibility") == "private", "vault_must_be_private")
        require(metadata.get("default_branch") == "main", "vault_branch_must_be_main")
        self.head = self.api("/git/ref/heads/main")["object"]["sha"]
        self.tree = self.api("/git/commits/" + self.head)["tree"]["sha"]
        return self

    def read(self, path):
        require(self.head is not None and safe_path(path), "invalid_vault_path")
        # Resolve every read against the same immutable revision, including the config and inbox.
        result = self.api("/contents/" + path + "?ref=" + self.head)
        require(result.get("encoding") == "base64" and result.get("size", MAX_BYTES + 1) <= 600_000,
                "vault_file_too_large")
        return json.loads(base64.b64decode(result["content"], validate=False))

    def read_optional(self, path, default):
        try:
            return self.read(path)
        except SourceFailure as error:
            if error.status == 404:
                return default
            raise

    def write(self, files):
        require(self.head is not None and len(files) <= 100, "invalid_commit")
        # Recheck privacy immediately before the write; no tokens or private bytes enter logs.
        metadata = self.api()
        require(metadata.get("private") is True and metadata.get("visibility") == "private", "vault_must_be_private")
        entries = []
        for path, content in sorted(files.items()):
            require(safe_path(path), "invalid_vault_path")
            text = canonical(content) + "\n"
            require(len(text.encode()) <= 600_000, "vault_file_too_large")
            blob = self.api("/git/blobs", "POST", {"content": text, "encoding": "utf-8"})["sha"]
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob})
        tree = self.api("/git/trees", "POST", {"base_tree": self.tree, "tree": entries})["sha"]
        commit = self.api("/git/commits", "POST", {"message": "analytics: update private evidence",
                                                  "tree": tree, "parents": [self.head]})["sha"]
        # A concurrent update creates a sibling commit and GitHub rejects this non-fast-forward.
        self.api("/git/refs/heads/main", "PATCH", {"sha": commit, "force": False})
        self.head, self.tree = commit, tree
        return commit


def safe_path(path):
    return (isinstance(path, str) and len(path) <= 200 and ".." not in path
            and re.fullmatch(r"[A-Za-z0-9_/-]+\.json", path) is not None)
