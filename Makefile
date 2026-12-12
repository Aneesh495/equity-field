PYTHON ?= python3
APP = $(PYTHON) -m equity_field
BUNDLE ?= evidence/demo
PROFILE ?= quick
RESEARCH ?= evidence/holdout-$(PROFILE)
ACCEPTANCE ?= evidence/acceptance
SOURCE ?=
INPUT ?=
PLAN ?=
METHOD ?=

.PHONY: bootstrap doctor build test history calendar audit-input actions run demo holdout verify bench acceptance docs release
bootstrap: doctor
doctor:
	$(APP) doctor
build:
	$(PYTHON) -m compileall -q equity_field
test:
	$(PYTHON) -m unittest discover -s tests -v
history:
	$(APP) history $(if $(INPUT),--input "$(INPUT)",)
calendar:
	$(APP) calendar
audit-input:
	$(APP) audit-input --input "$(INPUT)"
actions:
	$(APP) actions $(if $(INPUT),--input "$(INPUT)",)
run:
	$(APP) run --input "$(INPUT)" --plan "$(PLAN)" --out "$(BUNDLE)"
demo:
	$(APP) demo --out "$(BUNDLE)"
holdout:
	$(APP) holdout --profile "$(PROFILE)" --out "$(RESEARCH)" $(if $(INPUT),--input "$(INPUT)" --method "$(METHOD)",)
verify:
	$(APP) verify "$(BUNDLE)" $(if $(SOURCE),--expected-source "$(SOURCE)",) $(if $(INPUT),--input "$(INPUT)",) $(if $(METHOD),--method "$(METHOD)",)
bench:
	$(PYTHON) tools/bench.py
acceptance: build test
	$(APP) demo --out "$(ACCEPTANCE)/demo"
	$(APP) verify "$(ACCEPTANCE)/demo" $(if $(SOURCE),--expected-source "$(SOURCE)",)
	$(APP) controls "$(ACCEPTANCE)/demo" --out "$(ACCEPTANCE)/controls.json"
	$(APP) holdout --profile "$(PROFILE)" --out "$(ACCEPTANCE)/holdout"
	$(APP) verify "$(ACCEPTANCE)/holdout" $(if $(SOURCE),--expected-source "$(SOURCE)",)
	$(APP) controls "$(ACCEPTANCE)/holdout" --out "$(ACCEPTANCE)/research-controls.json"
	$(APP) calendar --out "$(ACCEPTANCE)/nyse-sessions.json" > /dev/null
	$(APP) audit-input --input "$(ACCEPTANCE)/holdout/input.json" --out "$(ACCEPTANCE)/input-audit.json" > /dev/null
docs:
	$(PYTHON) tools/docs.py
release:
	bash tools/package.sh
