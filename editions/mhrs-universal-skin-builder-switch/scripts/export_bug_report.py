#!/usr/bin/env python3
"""Share only allowlisted stage/choice/counters. No paths, messages or user strings."""
import argparse
import json
from pathlib import Path
import sys
from check_reports import load

STAGES = {'CONFIG','TEMPLATE','INPUT','DECIMATE','RIG','PHYSICS','MATERIAL','BLENDER',
          'SEARCH','BUILD','VERIFY','PREVIEW','BUNDLE','PUBLISH','AWAIT_CHOICE','AWAIT_SEAM_CHOICE','WAIT_BLEND'}


def summarize(root):
    report = load(root,'pipeline_report.json')
    if not report:
        raise ValueError('missing report')
    history = load(root,'repair_report.json')
    stage = report.get('stage')
    choice = report.get('choice')
    version = (Path(__file__).resolve().parents[1]/'VERSION').read_text().strip()
    return dict(platform='NSW',version=version, python='%d.%d'%sys.version_info[:2],
                stage=stage if isinstance(stage,str) and stage in STAGES else 'UNKNOWN',
                choice=choice if type(choice) is int and choice in (1,2,3) else None,
                publishable=report.get('publishable') is True,
                failed_counts=[len(t['failures']) if isinstance(t.get('failures'),list) else None
                               for t in history.get('attempts',[])[:32] if isinstance(t,dict)])


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('root',type=Path);args=ap.parse_args()
    try: print(json.dumps(summarize(args.root),indent=2))
    except (ValueError,TypeError,KeyError,AttributeError,OSError,RecursionError):
        ap.exit(2,'Missing or invalid reports. Use the original build output directory.\n')
