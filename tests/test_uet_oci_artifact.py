"""Exercise the CI release binding offline with a minimal OCI layout."""

from hashlib import sha256
from io import BytesIO
import json
import tarfile

import pytest

from scripts.release.verify_uet_oci_artifact import OCI_MANIFEST, verify_archive


@pytest.mark.parametrize("fault", [None, "layer", "image", "revision", "runtime"])
def test_retained_archive_must_match_the_tested_lite_image(tmp_path, fault):
    commit = "f" * 40
    source = "e" * 40 if fault == "revision" else commit
    payloads = {}

    def blob(payload, media_type):
        digest = sha256(payload).hexdigest()
        payloads[f"blobs/sha256/{digest}"] = payload
        return {"digest": f"sha256:{digest}", "size": len(payload), "mediaType": media_type}

    config = blob(json.dumps({"os": "linux", "architecture": "amd64", "config": {
        "Labels": {"org.opencontainers.image.revision": source}}}).encode(),
        "application/vnd.oci.image.config.v1+json")
    layer = blob(b"sample", "application/vnd.oci.image.layer.v1.tar+gzip")
    descriptor = blob(json.dumps({"mediaType": OCI_MANIFEST, "config": config,
                                  "layers": [layer]}).encode(), OCI_MANIFEST)
    payloads["index.json"] = json.dumps({"manifests": [descriptor]}).encode()
    if fault == "layer":
        payloads["blobs/sha256/" + layer["digest"].split(":")[1]] = b"mutate"
    archive = tmp_path / "candidate.oci.tar"
    with tarfile.open(archive, "w:") as bundle:
        for name, payload in payloads.items():
            item = tarfile.TarInfo("./" + name)
            item.size = len(payload)
            bundle.addfile(item, BytesIO(payload))
    container = {"source_commit": commit, "image_id": layer["digest"] if fault == "image" else config["digest"],
                 "state": {"ExitCode": 0, "OOMKilled": False}}
    runtime = {"source_commit": commit, "snapshot": "candidate", "gate": "NOT_MET" if fault == "runtime" else "PASS",
               "runtime_identity": {"source_commit": commit, "index": {"corpus_id": "candidate"}}}
    if fault:
        with pytest.raises(ValueError):
            verify_archive(archive, container, runtime)
    else:
        receipt = verify_archive(archive, container, runtime)
        assert receipt["oci_manifest_digest"] == descriptor["digest"]
        assert receipt["tested_image_config_digest"] == container["image_id"]
        assert receipt["oci_archive_sha256"] == sha256(archive.read_bytes()).hexdigest()
        assert receipt["deployed"] is False
