PY ?= python3
DATA ?= data

review:            ## write company_review.csv from $(DATA)
	$(PY) -m billpay review --data $(DATA) --out company_review.csv
test:              ## run the test suite
	$(PY) -m unittest discover -s tests
eval:              ## backtest the match suggester
	$(PY) -m billpay eval --data $(DATA)
analysis:          ## numbers behind the memo -> out/
	$(PY) -m billpay analysis --data $(DATA) --out out
serve:             ## web app on http://127.0.0.1:8000
	$(PY) -m billpay serve --data $(DATA)
docker:            ## build and run the prod image locally
	docker build -t billpay-review . && docker run --rm -p 8000:8000 -e APP_USER=demo -e APP_PASS=demo billpay-review
.PHONY: review test eval analysis serve docker
