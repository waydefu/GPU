#!/bin/bash
# O2: mechanism cost x placement, CLOUD-x86_64-VM, run ONLY under the bench lock.
cd "$(dirname "$0")"
for c in "-1,-1" "0,0" "0,1"; do echo "## placement tracer,tracee=$c"; TMPDIR=$PWD ./f8x-mechbench -n 40000 -c $c all 2>/dev/null; done
