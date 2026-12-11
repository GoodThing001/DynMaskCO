#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PY=/home/hzeng/envs/cc_compare/bin/python
export PIP_DISABLE_PIP_VERSION_CHECK=1
"$PY" -m pip install --only-binary=:all: --target "$PWD/python_deps" --no-deps \
  pyvroom==1.15.2 vrp-cli==1.22.1 pyvrp==0.13.1 vrplib==2.1.0 > python_install.log 2>&1 &
python_pid=$!
if [ ! -d apache-maven-3.9.11 ]; then
  curl --fail --silent --show-error https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/3.9.11/apache-maven-3.9.11-bin.tar.gz -o maven.tar.gz
  tar -xzf maven.tar.gz
fi
./apache-maven-3.9.11/bin/mvn -B -Dmaven.repo.local="$PWD/maven_cache" dependency:copy-dependencies -DoutputDirectory="$PWD/java_deps" > java_install.log 2>&1 &
java_pid=$!
python_status=0
java_status=0
wait "$python_pid" || python_status=$?
wait "$java_pid" || java_status=$?
[[ "$python_status" == 0 && "$java_status" == 0 ]]
java -version
PYTHONPATH="$PWD/python_deps" "$PY" -c 'from importlib.metadata import version; print({p:version(p) for p in ("pyvroom","vrp-cli","pyvrp","vrplib")})'
