#!/usr/bin/env bash
# Starts the bridge. Topics stay on this laptop unless UNISON_LAN=1 (./unison.sh ros --wifi).
cd "$(dirname "$0")" && exec ./shell.sh /usr/bin/python3 bridge.py ../.run/ros.sock
