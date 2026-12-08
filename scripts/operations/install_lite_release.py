"""Install one explicitly selected, checksum-pinned UET Lite corpus."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import yaml


def install_lite_release(variant, releases, output):
    if variant == "frozen":
        frozen = json.loads((releases / "reviewed-index-20261129.manifest.json").read_text(encoding="utf-8"))
        archive = releases / frozen["archive"]
        expected_archive_hash = frozen["archive_sha256"]
        external_manifest = (releases / "uet_lite_bm25.yaml").read_bytes()
    elif variant == "quality-recovery":
        archive = releases / "quality-recovery-candidate.zip"
        expected_archive_hash = "91eabf87eaac77127811204380f5997588b1c170a6554e7be1c03227ed805ea1"
        external_manifest = None
    else:
        raise ValueError("Unknown UET Lite index variant")
    if sha256(archive.read_bytes()).hexdigest() != expected_archive_hash:
        raise ValueError("UET Lite archive checksum mismatch")

    with ZipFile(archive) as package:
        files = {name: package.read(name) for name in ("bm25.json", "sources.json")}
        manifest_bytes = external_manifest if external_manifest is not None else package.read("manifest.yaml")

    manifest = yaml.safe_load(manifest_bytes)
    if manifest["deployment_profile"] != "uet-lite-bm25":
        raise ValueError("Unexpected UET deployment profile")
    for name, contents in files.items():
        hash_key = name.removesuffix(".json") + "_sha256"
        if sha256(contents).hexdigest() != manifest[hash_key]:
            raise ValueError(f"UET Lite index checksum mismatch: {name}")
    if len(json.loads(files["bm25.json"])["items"]) != manifest["item_count"]:
        raise ValueError("UET Lite index item count mismatch")

    output.mkdir(parents=True)
    for name, contents in files.items():
        (output / name).write_bytes(contents)
    (output / "manifest.yaml").write_bytes(manifest_bytes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=("frozen", "quality-recovery"))
    parser.add_argument("releases", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    install_lite_release(args.variant, args.releases, args.output)
