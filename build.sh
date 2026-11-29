#!/usr/bin/env bash
set -e

pip install -r requirements.txt
npm install --prefix frontend
npm --prefix frontend run build
