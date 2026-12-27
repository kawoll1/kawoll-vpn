#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
classes=$(mktemp -d)
trap 'rm -rf "$classes"' EXIT
src=app/src/main/java/pro/kawoll/vpn
"${JAVA_HOME:+$JAVA_HOME/bin/}javac" --release 17 -d "$classes" \
    "$src/DestinationRules.java" "$src/SplitPolicy.java" "$src/ServerFailover.java" \
    "$src/UpdatePolicy.java" tests/DestinationRulesTest.java tests/ServerFailoverTest.java tests/UpdatePolicyTest.java
"${JAVA_HOME:+$JAVA_HOME/bin/}java" -cp "$classes" pro.kawoll.vpn.DestinationRulesTest
"${JAVA_HOME:+$JAVA_HOME/bin/}java" -cp "$classes" pro.kawoll.vpn.ServerFailoverTest
"${JAVA_HOME:+$JAVA_HOME/bin/}java" -cp "$classes" pro.kawoll.vpn.UpdatePolicyTest
