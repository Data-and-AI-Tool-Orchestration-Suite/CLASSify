import sys
import json
import time
import os
import glob
from clearml import Task
from urllib.parse import quote
import requests
import boto3
from s3transfer import TransferConfig, S3Transfer
import configparser
import models
from utils import *
from botocore.config import Config

def get_error(job_id):
    try:
        log_file = f"/project/vbu231_dgxclass24/slurm-{job_id}.err"
        if os.path.exists(log_file):
            with open(log_file, 'r') as f:
                lines = f.readlines()
            if len([s for s in lines if 'DUE TO TIME LIMIT' in s]) > 0:
                return "Job exceeded maximum time limit of 12 hours."
            else:
                return "Error in script execution. Feel free to reach out to our team for troubleshooting."
        else:
            return "Log file not saved."

    except Exception as e:
        return str(e)

config = configparser.ConfigParser()
script_dir = os.path.dirname(os.path.abspath(__file__))
config_filepath = os.path.join(script_dir, 'config.ini')
config.read(config_filepath)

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

def main(task_id=None):
    if not task_id:
        task_id = sys.argv[1]
    file_prefix = config['API Server']['file_prefix']
    if file_prefix == "''":
        file_prefix = ''

    if os.path.isfile(os.path.join(script_dir, 'save_'+task_id+'.json')):
        filepath = os.path.join(script_dir, '/save_' + task_id + '.json')
    else:
        return #No file saved means the job finished successfully

    if '/project/vbu231_dgxclass24' in script_dir: #NEED TO CHECK IF THIS WORKS!!!
        job_id = os.getenv('SLURM_JOB_ID')
        error = get_error(job_id)
        with open('output_' + task_id + '.txt', 'a') as output_f:
            output_f.write(error)

    with open(filepath, 'r') as f:
        dict = json.load(f)
    data = dict['data']
    time1 = dict['time1']
    out_name = dict['out_name']
    task_id = data['task_id']
    server = dict['server']

    S3_CONNECTION = s3_connect(aws_endpoint_url, aws_access_key_id, aws_secret_access_key)

    #Save results that we have so far
    results_filepath = os.path.join(script_dir, 'model_results_' + task_id + '.json')
    rates_filepath = os.path.join(script_dir, 'positive_rates_' + task_id + '.json')
    try:
        with open(results_filepath, 'r') as f:
            results_dict = json.load(f)
        with open(rates_filepath, 'r') as f:
            rates_dict = json.load(f)
        args = dotdict(json.loads(data['args']))
        models.write_report(args, results_dict, S3_CONNECTION, out_name, rates_dict) #Write report with the results we have
    except:
        pass #If no results, just move on

    time2 = time.time()
    data['time'] = time2 - time1

    try:
        response = S3Transfer(S3_CONNECTION['client'], S3_CONNECTION['config']).upload_file(
            'output_' + task_id + '.txt', 'classify', quote(out_name + '_output_log'))
    except:
        print('Failed to save output log due to storage error')
    training_task = Task.get_task(task_id=task_id)
    training_task.get_logger().report_text("Finished training")
    training_task.mark_completed()
    training_task.close()

    for joblib_file in glob.glob('*.joblib'):  # Remove any local joblib or png files created
        os.remove(joblib_file)

    time.sleep(0.5)
    for png_file in glob.glob('*.png'):
        os.remove(png_file)
    os.remove('output_' + task_id + '.txt')

    response = requests.post(server + '/finished_training', data=data)  # Notify api.py
    try:
        os.remove(file_prefix+'save_' + task_id + '.json')
    except:
        pass
    try:
        os.remove(file_prefix+'model_results_' + task_id + '.json')
    except:
        pass
    try:
        os.remove(file_prefix+'positive_rates_' + task_id + '.json')
    except:
        pass

if __name__ == "__main__":
    main()

