FROM python:3.12-slim
#FROM ubuntu:22.04

RUN mkdir /workspace
COPY api.py /workspace
COPY requirements.txt /workspace
COPY models.py /workspace
COPY startup.sh /workspace
WORKDIR /workspace

RUN apt-get update && apt-get install -y build-essential && \
    apt-get clean && rm -rf /var/lib/apt/lists/*
#RUN apt-get update -y
#RUN apt-get install python3.12 -y
#RUN apt-get install python3.12-pip -y

RUN pip install --no-cache-dir -r requirements.txt
RUN chmod +x /workspace/startup.sh
ENTRYPOINT /bin/bash /workspace/startup.sh
