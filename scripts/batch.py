"""Portable GFS batch export/import. Only expected filenames are accepted."""
import argparse
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from frontend.forecast import LEVELS, prepare
from scripts.generate_manifest import main as publish
import config

DATA = Path(config.DATA_DIR)


def names(cycle):
    if not re.fullmatch(r"[0-9]{8}_(00|06|12|18)", cycle):
        raise ValueError("Invalid GFS cycle")
    return [f"gfs_{field}_{level}_{cycle}_f{hour}.grib2" for hour in config.FORECAST_HOURS
            for field, level in LEVELS.items() if (field,hour)!=("precipitation","000")]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def export_batch(target):
    cycle=json.loads((DATA/"manifest.json").read_bytes())["latest_cycle"]["key"]
    with TemporaryDirectory(dir=target.parent) as tmp:
        path=Path(tmp)/"batch.zip"
        with ZipFile(path,"w") as bundle:
            hashes={}
            for name in names(cycle):
                src=DATA/"raw"/name
                hashes[name]=digest(src)
                bundle.write(src,name)
            bundle.writestr("batch.json",json.dumps({"cycle":cycle,"sha256":hashes}))
        os.replace(path,target)


def import_batch(target, *, archive=False, progress=None):
    with TemporaryDirectory(dir=DATA) as tmp, ZipFile(target) as bundle:
        if bundle.getinfo("batch.json").file_size > 1024*1024:
            raise ValueError("批次清单过大")
        meta=json.loads(bundle.read("batch.json"))
        cycle=meta["cycle"]
        expected=names(cycle)
        if sorted(bundle.namelist())!=sorted(["batch.json",*expected]) or set(meta["sha256"])!=set(expected):
            raise ValueError("批次文件不完整")
        staged=[]
        for i,name in enumerate(expected,1):
            if bundle.getinfo(name).file_size > 64*1024*1024:
                raise ValueError("预报文件过大")
            path=Path(tmp)/name
            with bundle.open(name) as src,path.open("wb") as dst:
                shutil.copyfileobj(src,dst)
            if digest(path)!=meta["sha256"][name]:
                raise ValueError("校验失败 "+name)
            dst=DATA/"raw"/name
            if dst.exists():
                if digest(dst)!=meta["sha256"][name]:
                    raise ValueError("同批次文件冲突 "+name)
            else:
                staged.append((path,dst))
            if progress:
                progress("核验预报文件",i,len(expected))
        for path,dst in staged:
            os.replace(path,dst)
        if not archive:
            if progress:
                progress("校验时次并准备地图")
            activate(cycle)


def activate(cycle):
    names(cycle)
    prepare(cycle,map(int,config.FORECAST_HOURS))
    publish(cycle)


def prune_cache():
    # Raw GRIBs are authoritative. Orphaned decoded arrays can be removed.
    for path in (DATA/"forecast-cache").glob("gfs_*.npz"):
        if not (DATA/"raw"/(path.stem+".grib2")).exists():
            path.unlink(missing_ok=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true",help="使用独立的 offline-data 目录")
    parser.add_argument("action",choices=["export","import","archive","activate"])
    parser.add_argument("target")
    args=parser.parse_args()
    if args.action=="activate":
        activate(args.target)
    elif args.action in ("import","archive"):
        import_batch(Path(args.target),archive=args.action=="archive")
    else:
        export_batch(Path(args.target))
