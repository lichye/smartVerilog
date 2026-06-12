.PHONY: table figure collect clean-tables

PYTHON ?= python3

table: collect
	$(PYTHON) scripts/make_isolation_table.py

figure: table
	$(PYTHON) scripts/make_isolation_figure.py

collect:
	$(PYTHON) scripts/collect_results.py

clean-tables:
	rm -f Table/results.csv Table/results.md \
	      Table/policy_summary.csv Table/policy_summary.md \
	      Table/isolation_study.csv Table/isolation_study.md \
	      Table/isolation_study.tex \
	      Table/isolation_study_figure.svg \
	      Table/isolation_study_figure.tex
