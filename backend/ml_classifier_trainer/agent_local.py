from clearml import Task, Dataset
from clearml_agent.backend_api.session.client import APIClient
import time
from utils import *
from models import trainer
import requests
import json
import glob
import os
import pandas as pd
import configparser
import boto3
from s3transfer import TransferConfig, S3Transfer
from io import StringIO
from urllib.parse import quote
from charset_normalizer import detect
import run_job



config = configparser.ConfigParser()
script_dir = os.path.dirname(os.path.abspath(__file__))
config_filepath = os.path.join(script_dir, 'config.ini')
config.read(config_filepath)
queue = config.get('API Server', 'queue')
# server_ip = config.get('API Server', 'api_ip')
# server_port = config.get('API Server', 'api_port')

#server = 'https://data.ai.uky.edu/classify/api'
dataset_project = 'ml_classifier_trainer'
client = APIClient()
while True:

    queues = client.queues

    queue_id = None
    for q in queues.get_all():
        if q.name == queue:
            queue_id = q.id

    ml_train_class_queue = queues.get_by_id(queue_id)
    task_queue = ml_train_class_queue.get_next_task()

    task_id = None
    if task_queue.response._property_entry == None:
        pass
    else:
        task_id = task_queue.response._property_entry.task

    if task_id != None:
        run_job.main(task_id)
        
    time.sleep(1)
