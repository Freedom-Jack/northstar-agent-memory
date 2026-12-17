"""Run restoration rejection controls without cloning or writing to a profile."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from restore_candidate import BASE,restore


def check(folder):
    out=folder/"new"
    bundle=folder/"sample.zip"
    manifest="experiments/northstar-22/manifest.json"
    checks=[]
    def verify(tag,files=None,*,head=BASE,claim=None,extra=False,wrong_bundle=False):
        files=files or ["sample.txt"]
        meta={p:dict(sha256_lf=claim or sha256(b"synthetic").hexdigest()) for p in files}
        with ZipFile(bundle,"w") as z:
            z.writestr(manifest,json.dumps(dict(head=head,files=meta)))
            for name in files:
                z.writestr(name,b"synthetic")
            if extra:
                z.writestr("undisclosed.txt",b"extra")
        checksum=sha256(bundle.read_bytes()).hexdigest()
        try:
            restore(folder,bundle,"0"*64 if wrong_bundle else checksum,out)
        except ValueError:
            assert not out.exists()
        else:
            raise AssertionError(tag)
        checks.append(tag)
    verify("wrong_digest",wrong_bundle=True)
    verify("wrong_head",head="0"*40)
    verify("wrong_member",claim="1"*64)
    verify("undisclosed_member",extra=True)
    verify("name_collision",["File.txt","file.txt"])
    for bad in ("../escape","x/../../escape","/root","x/.git/config","a\\b","file:stream","x/../f","x. "):
        verify(bad,[bad])
    out.mkdir()
    marker=out/"keep.txt"
    marker.write_bytes(b"unchanged")
    try:
        restore(folder,bundle,sha256(bundle.read_bytes()).hexdigest(),out)
    except FileExistsError:
        assert marker.read_bytes()==b"unchanged"
        checks.append("existing_destination")
    else:
        raise AssertionError("would write an existing destination")
    print(len(checks),"rejected restores, existing marker unchanged")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder))
