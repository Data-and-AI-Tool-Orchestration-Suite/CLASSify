import sys
import numpy as np
import pandas as pd
from clearml import Task, Dataset
from clearml_agent.backend_api.session.client import APIClient
import time
from utils import *
from models import trainer
import requests
import json
import glob
import os
import configparser
import boto3
from s3transfer import TransferConfig, S3Transfer
from io import StringIO
from charset_normalizer import detect
from urllib.parse import quote
import epilog
from botocore.config import Config

config = configparser.ConfigParser()
script_dir = os.path.dirname(os.path.abspath(__file__))
config_filepath = os.path.join(script_dir, 'config.ini')
config.read(config_filepath)
server = config['API Server']['server']
file_prefix = config['API Server']['file_prefix']
api_key = config['API Server']['api_key']
if file_prefix == "''":
    file_prefix = ''

# if os.path.isfile('/project/vbu231_dgxclass24/config.ini'): #Must be dgx (NEED TO CHANGE THIS TO BE MORE GENERAL!)
#     config.read('/project/vbu231_dgxclass24/config.ini')
#     dgx = True
#     server = 'https://data.ai.uky.edu/classify/api'
#     file_prefix = '/project/vbu231_dgxclass24/'
# else:
#     config.read('config.ini')
#     dgx = False
#     server = 'http://localhost:5050'
#     file_prefix = ''

# server_ip = config.get('API Server', 'api_ip')
# server_port = config.get('API Server', 'api_port')
aws_access_key_id = config['S3 Server']['aws_access_key_id']
aws_secret_access_key = config['S3 Server']['aws_secret_access_key']
aws_endpoint_url = config['S3 Server']['aws_endpoint_url']

def s3_connect(aws_endpoint_url, aws_access_key_id, aws_secret_access_key):
    timeout_config = Config(
        connect_timeout=10,
        read_timeout=30,
        retries={'max_attempts': 3}
    )
    myconfig = TransferConfig(
		multipart_threshold=9999999999999999,  # workaround for 'disable' auto multipart upload
		# multipart_threshold=1,  # workaround for 'disable' auto multipart upload
		max_concurrency=10,
		num_download_attempts=10,
	)
    s3_resource = boto3.resource('s3',
								 endpoint_url=aws_endpoint_url,
								 aws_access_key_id=aws_access_key_id,
								 aws_secret_access_key=aws_secret_access_key,
								 aws_session_token=None)

    s3_client = boto3.client('s3',
							 endpoint_url=aws_endpoint_url,
							 aws_access_key_id=aws_access_key_id,
							 aws_secret_access_key=aws_secret_access_key,
							 aws_session_token=None,
                             config=timeout_config)

    return {
		'config': myconfig,
		'resource': s3_resource,
		'client': s3_client
	}
S3_CONNECTION = s3_connect(aws_endpoint_url, aws_access_key_id, aws_secret_access_key)

def main(task_id=None):

    time1 = time.time()
    # do training
    if not task_id:
        task_id = sys.argv[1]
    # with open('/project/vbu231_dgxclass24/output.txt', 'w') as file:
    #    print(task_id, file=file)
    #server = 'https://data.ai.uky.edu/classify/api'
    dataset_project = 'ml_classifier_trainer'
    training_task = Task.get_task(task_id=task_id)
    Task.dequeue(training_task)
    training_task.mark_started()
    args = training_task.get_parameters_as_dict(cast=True)['General']
    training_task.get_logger().report_text('Starting training')
    args = dotdict(args)
    dataset_path = args['dataset_path']  # Get dataset name
    args['file_prefix'] = file_prefix
    dataset_name = dataset_path.rsplit('/', 1)[-1]
    out_name = dataset_name[:-4]
    underscore_index = out_name.rfind('_')
    user_id = out_name[underscore_index+1:]
    print(f"Report ID {args['report_uuid']} for user {user_id}")
    full_dataset_name = out_name + '_dataset'

    try:
        response = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(full_dataset_name))
        file_binary_content = response['Body'].read()
        detected_encoding = detect(file_binary_content)['encoding']  # Flexible to different encoding schemas
        response_content = file_binary_content.decode(detected_encoding)
        response_buffer = StringIO(response_content)
        full_dataset = pd.read_csv(response_buffer, index_col='index')
    except:
        with open(file_prefix+'output_' + task_id + '.txt', 'a') as output_f:
            output_f.write('Failed to read .csv file. Ensure it is properly formatted and all rows/columns were not dropped.')
        try:
            response = S3Transfer(S3_CONNECTION['client'], S3_CONNECTION['config']).upload_file(
                file_prefix+'output_' + task_id + '.txt', 'classify', quote(out_name + '_output_log'))
        except:
            print('Failed to save output log due to storage error')
        training_task.get_logger().report_text("Finished training")
        training_task.mark_completed()
        training_task.close()
        response = requests.post(server + '/finished_training', data={'task_id': task_id, 'args': json.dumps(args), 'time':0}, headers={'Authorization': f'Bearer {api_key}', 'Accept': 'application/json'})
        print(f"{args['report_uuid']} {user_id}")
        return


    if 'separate_testset' not in args: # for the unsupervise learning, these params are not user set.

        args['separate_testset'] = False
        args['shap_feature_explainability'] = False
        args['synthesize_original'] = False
        args['synthesize_new'] = False

    if args['separate_testset']:  # If theres a testset, get that from s3 too
        testset_name = out_name + '_testset'
        try:
            response = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(testset_name))
            file_binary_content = response['Body'].read()
            detected_encoding = detect(file_binary_content)['encoding']  # Flexible to different encoding schemas
            response_content = file_binary_content.decode(detected_encoding)
            response_buffer = StringIO(response_content)
            testset_df = pd.read_csv(response_buffer)
            if 'index' in testset_df.columns:
                testset_df.set_index('index', inplace=True)
            if 'Index' in testset_df.columns:
                testset_df.set_index('Index', inplace=True)
        except:
            testset_df = None
            print('Failed to retrieve testset from storage')
    else:
        testset_df = None

    print('Starting trainer')
    task_id = training_task.id
    data = {'task_id': task_id, 'args': json.dumps(args)}
    file_save = {'data':data, 'time1':time1, 'out_name':out_name, 'server':server}
    with open(file_prefix+'save_'+task_id+'.json', 'w') as f:
        json.dump(file_save, f)
    try:
        trainer(args, S3_CONNECTION, full_dataset, testset_df, server, out_name, task_id, api_key)
    except Exception as e:
        with open(file_prefix+'output_' + task_id + '.txt', 'a') as output_f:
            output_f.write(str(e))
    finally:
        #epilog.main(task_id)
        time2 = time.time()
        data['time'] = time2 - time1
        try:
            response = S3Transfer(S3_CONNECTION['client'], S3_CONNECTION['config']).upload_file(
                file_prefix+'output_' + task_id + '.txt', 'classify', quote(out_name + '_output_log'))
        except:
            print('Failed to save output log due to storage error')
        training_task.get_logger().report_text("Finished training")
        training_task.mark_completed()
        training_task.close()

        for joblib_file in glob.glob('*.joblib'):  # Remove any local joblib or png files created
            os.remove(joblib_file)

        time.sleep(0.5)
        for png_file in glob.glob('*.png'):
            os.remove(png_file)
        try:
            os.remove(file_prefix+'output_' + task_id + '.txt')
        except:
            pass

        response = requests.post(server + '/finished_training', data=data, headers={'Authorization': f'Bearer {api_key}', 'Accept': 'application/json'})  # Notify api.py
        try:
            os.remove(file_prefix+'save_' + task_id + '.json')
        except:
            pass
        try:
            os.remove(file_prefix+'model_results_' + task_id + '.json')
        except:
            pass
        if args['supervised'] == True:
            try:
                os.remove(file_prefix + 'positive_rates_' + task_id + '.json')
            except:
                pass
    print(f"{args['report_uuid']} {user_id}")


if __name__ == "__main__":
    main()
