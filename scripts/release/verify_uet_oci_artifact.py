"""Bind an OCI manifest and archive to the exact Lite container measured by CI."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
from tarfile import open as open_tar


OCI_MANIFEST = "application/vnd.oci.image.manifest.v1+json"
SHA256 = re.compile(r"sha256:[0-9a-f]{64}")


def read_oci_manifest(archive):
    with open_tar(archive, "r:") as bundle:
        members = {}
        for item in bundle.getmembers():
            name = item.name.removeprefix("./")
            if name in members:
                raise ValueError("Duplicate OCI archive member")
            members[name] = item

        def open_member(name):
            item = members.get(name)
            if item is None or not item.isfile():
                raise ValueError(f"Missing OCI archive file {name}")
            return bundle.extractfile(item)

        def verify_blob(descriptor, *, read=False):
            digest = descriptor.get("digest", "")
            if not SHA256.fullmatch(digest):
                raise ValueError("Invalid OCI blob digest")
            name = "blobs/sha256/" + digest.split(":", 1)[1]
            with open_member(name) as handle:
                if descriptor["size"] != members[name].size:
                    raise ValueError("OCI blob size mismatch")
                payload = handle.read() if read else None
                observed = sha256(payload) if read else file_digest(handle, "sha256")
                if "sha256:" + observed.hexdigest() != digest:
                    raise ValueError("OCI blob digest mismatch")
            return payload

        with open_member("index.json") as handle:
            descriptors = json.load(handle)["manifests"]
        if len(descriptors) != 1 or descriptors[0]["mediaType"] != OCI_MANIFEST:
            raise ValueError("Expected a single deployable OCI image manifest")
        raw_manifest = verify_blob(descriptors[0], read=True)
        manifest = json.loads(raw_manifest)
        config = json.loads(verify_blob(manifest["config"], read=True))
        if config["os"] != "linux" or config["architecture"] != "amd64":
            raise ValueError("Expected a Linux amd64 OCI image")
        for layer in manifest["layers"]:
            verify_blob(layer)
    return raw_manifest, manifest, config


def verify_archive(archive, container, runtime):
    raw_manifest, manifest, config = read_oci_manifest(archive)
    digest = manifest.get("config", {}).get("digest", "")
    if manifest.get("mediaType") != OCI_MANIFEST or digest != container["image_id"]:
        raise ValueError("OCI manifest does not identify the tested image configuration")

    state = container["state"]
    identity = runtime["runtime_identity"]
    commit = identity["source_commit"]
    label = (config.get("config", {}).get("Labels") or {}).get("org.opencontainers.image.revision")
    if (not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit)
            or runtime["source_commit"] != commit or container["source_commit"] != commit or label != commit
            or runtime["snapshot"] != identity["index"]["corpus_id"]
            or runtime["gate"] != "PASS" or state["ExitCode"] != 0 or state["OOMKilled"]):
        raise ValueError("Lite runtime measurements do not qualify this archive")
    with archive.open("rb") as handle:
        archive_hash = file_digest(handle, "sha256").hexdigest()
    return {"kind": "uet_lite_tested_oci", "source_commit": commit,
            "oci_manifest_digest": "sha256:" + sha256(raw_manifest).hexdigest(),
            "oci_archive_sha256": archive_hash, "tested_image_config_digest": digest,
            "runtime_identity": identity, "deployed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "container", "runtime", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    receipt = verify_archive(args.archive, json.loads(args.container.read_bytes()),
                             json.loads(args.runtime.read_bytes()))
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(receipt, handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
