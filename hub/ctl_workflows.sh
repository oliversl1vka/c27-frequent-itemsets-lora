#!/bin/bash
# List c27-ctl workflows and recent runs (names/status only). Token read from mode-600 env file, never echoed.
set +x
( set -a; . ~/.c27/ctl_dispatch.env; set +a
  A=(-H "Authorization: Bearer $CTL_DISPATCH_TOKEN" -H "Accept: application/vnd.github+json" -H "X-GitHub-Api-Version: 2022-11-28")
  curl -s "${A[@]}" https://api.github.com/repos/c27-ctl-oliver/c27-ctl/actions/workflows | python3 -c "import json,sys;d=json.load(sys.stdin);[print('wf',w['path'],w['state'],w['name']) for w in d.get('workflows',[])]"
  curl -s "${A[@]}" "https://api.github.com/repos/c27-ctl-oliver/c27-ctl/actions/runs?per_page=10" | python3 -c "import json,sys;d=json.load(sys.stdin);[print('run',r['id'],r['path'],r['status'],r['conclusion'],r['created_at']) for r in d.get('workflow_runs',[])]"
)
