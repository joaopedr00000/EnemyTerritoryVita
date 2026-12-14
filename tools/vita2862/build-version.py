#!/usr/bin/env python3
import datetime, pathlib, subprocess, uuid
sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
uid=str(uuid.uuid5(uuid.NAMESPACE_URL,"https://github.com/joaopedr00000/EnemyTerritoryVita/commit/"+sha))
defines={
"ETL_BUILD_VERSION":'"v2.86.2-vita-'+sha[:12]+'"',
"ETL_BUILD_VERSION_SHORT":'"v2.86.2-vita"',
"ETL_BUILD_VERSION_INT":"286020001",
"ETL_BUILD_PRODUCT_VERSION":"2,86,2,1",
"ETL_BUILD_PRODUCT_VERSION_STR":'"2.86.2.1"',
"ETL_BUILD_TIME":'"'+datetime.datetime.now(datetime.timezone.utc).isoformat()+'"',
"ETL_BUILD_FEATURES":'"vita, experimental"',
"ETL_BUILD_VERSION_ID":'"'+uid+'"'
}
header=pathlib.Path("include/version_generated.h")
header.parent.mkdir(exist_ok=True)
header.write_text("\n".join(["#ifndef INCLUDE_VERSION_GENERATED_H","#define INCLUDE_VERSION_GENERATED_H"]+["#define "+k+" "+v for k,v in defines.items()]+["#endif",""]))
assert len(header.read_text().splitlines())==11
