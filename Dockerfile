FROM python:3.14-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system naseptavac && install -d -o naseptavac /app/data
COPY *.py VERSION banky.json banky_czsk.json datovky_ovm.json dic_staty.json jednorazove.txt jmena.tsv nace.json nace_sk.json ovm_sk.json postovni_servery.json tld.txt zeme.json ./
COPY static static
USER naseptavac
ENV HOST=0.0.0.0 PORT=3070 PYTHONUNBUFFERED=1
VOLUME /app/data
EXPOSE 3070
CMD ["python", "server.py", "--stahni"]
