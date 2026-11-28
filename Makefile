PY ?= .venv/bin/python
.PHONY: setup data test rq1 rq2 rq3 validate release package paper all

setup:
	python3 -m venv .venv && $(PY) -m pip install -r requirements.txt

data:            ## download the GitSkills Parquet mirror (about 13.4 GB)
	sh scripts/download_gitskills.sh

test:
	$(PY) -m pytest -q tests

data/derived/reps_meta.parquet:
	$(PY) pipeline/extract_meta.py
data/derived/refs.parquet:
	$(PY) pipeline/extract_refs.py
data/derived/minhash.parquet:
	$(PY) pipeline/extract_minhash.py

rq1: data/derived/reps_meta.parquet   ## context budget
	$(PY) pipeline/rq1_budget.py
rq2: data/derived/refs.parquet        ## missing bundled files
	$(PY) pipeline/rq2_refs.py
rq3: data/derived/minhash.parquet rq2 ## copy propagation (uses RQ2 output)
	$(PY) pipeline/rq3_copies.py

validate:        ## precision from the hand-labelled samples
	$(PY) pipeline/precision.py

release:         ## derived tables for the replication package (no skill text)
	$(PY) pipeline/release_derived.py

package: release ## anonymised replication zip
	sh replication/build.sh

paper:
	cd paper && tectonic main.tex

all: test rq1 rq2 rq3 validate paper
