import requests
import configparser
import json
import boto3
import time
import pandas as pd
import os
import smtplib
from email.message import EmailMessage
from api_functions import startTrainingJob
from botocore.config import Config

def upload_file_to_php(file_path, user_uuid, api_key):
    # Open the file to be uploaded
    with open(file_path, 'rb') as file:
        # Prepare the files and data payload
        files = {'file': file}

        # Send the POST request to the PHP endpoint
        response = requests.post(root_url+'/reports/submit', files=files, headers=headers)

        # Print the response from the PHP script
        return response.text

print("RUNNING")
config = configparser.ConfigParser()
script_dir = os.path.dirname(os.path.abspath(__file__))
config_filepath = os.path.join(script_dir, 'config.ini')
config.read(config_filepath)
api_key = config.get('API Server', 'automated_test_api_key')
user_uuid = config.get('API Server', 'user_id')
sender_email = config.get('API Server', 'sender_email')
email_app_password = config.get('API Server', 'email_app_password')
dataset_path = os.path.join(script_dir, 'testing.csv')
root_url = 'https://classify.ai.uky.edu'
headers = {'Authorization': f'Bearer {api_key}', 'Accept': 'application/json'}

#root_url = 'http://localhost:8082'

def run_test():
    filename = os.path.basename(dataset_path)
    training_status = startTrainingJob(dataset_path, ['randomforest'], headers)
    if isinstance(training_status, tuple):
        report_uuid = training_status[1]
        training_status = training_status[0]
    else:
        return training_status
    print(training_status)
    # response = upload_file_to_php(dataset_path, user_uuid, api_key) #Upload dataset to site
    # try:
    #     report_uuid = json.loads(response)['report_uuid']
    #     column_types = json.loads(response)['column_types']['data_types']
    # except:
    #     return 'Failed to upload initial file (php)'
    #
    # response = requests.post(root_url+'/actions/update_action', data={'report_uuid':report_uuid, 'action':'Uploaded dataset'},
    #                          headers=headers)
    #
    # column_result = []
    # for key in column_types.keys(): #Get column types and values
    #     column_result.append({'column':key, 'data_type':column_types[key], 'checked':True, 'missing':None, 'fill_value':None})
    #
    # response = requests.post(root_url+'/reports/set-column_changes', data={'report_uuid':report_uuid, 'column_changes':json.dumps(column_result)},
    #                          headers=headers) #Change column types
    #
    # if not json.loads(response.text)['success']:
    #     return 'Failed to change and save column types (python)'
    #
    # response = requests.get(root_url+'/reports/get-ml-opts', params={'unsstate':1},
    #                          headers=headers) #Get parameters
    # parameters = json.loads(response.text)['parameters']
    # args = []
    # shap = False
    # parameter_tune = False
    # models_to_train = ['randomforest']
    # for key in parameters.keys():
    #     if key == 'train_group':
    #         for model in parameters[key]['default']:
    #             if model in models_to_train:
    #                 args.append({'name': key, 'value': model})
    #     else:
    #         value = parameters[key]['default']
    #         if not shap and key == 'shap_feature_explainability':
    #             value = False
    #         if not parameter_tune and key == 'parameter_tune':
    #             value = False
    #         args.append({'name': key, 'value': value})
    # args.append({'name':'report_uuid', 'value':report_uuid})
    # args.append({'name':'class_column', 'value':'class'})
    # args.append({'name':'supervised', 'value':'True'})
    # args.append({'name':'autodetermineclusters', 'value':'False'})
    # response = requests.post(root_url+'/reports/start-training-job', data={'report_uuid':report_uuid, 'options':json.dumps(args)}, headers=headers) #Start training
    # if not json.loads(response.text)['success']:
    #     return 'Failed to start training job'
    # response = requests.post(root_url+'/actions/update_action', data={'report_uuid':report_uuid, 'action':'Submitted training job', 'addl_info':json.dumps({'models': models_to_train})}, headers=headers)

    time.sleep(300) #Wait for 5 minutes

    aws_access_key_id = config['S3 Server']['aws_access_key_id']
    aws_secret_access_key = config['S3 Server']['aws_secret_access_key']
    aws_endpoint_url = config['S3 Server']['aws_endpoint_url']
    timeout_config = Config(
        connect_timeout=10,
        read_timeout=30,
        retries={'max_attempts': 3}
    )
    s3 = boto3.client('s3', endpoint_url=aws_endpoint_url, aws_access_key_id=aws_access_key_id, aws_secret_access_key=aws_secret_access_key, aws_session_token=None, config=timeout_config)
    results_filename = filename[:-4]+'_'+user_uuid+'_results'
    local_filename = os.path.join(script_dir, 'local.csv')

    try:
        s3.download_file('classify', results_filename, local_filename)
        results = pd.read_csv(local_filename)
        print(results)
        os.remove(local_filename)
        message = ''
    except:
        message = "Results file not saved"

    response = requests.post(root_url + '/actions/update_action', data={'report_uuid': report_uuid, 'action': 'Deleted dataset'}, headers=headers)
    response = requests.post(root_url+'/reports/delete', data={'report_uuid':report_uuid}, headers=headers)
    if not json.loads(response.text)['success']:
        return 'Failed to delete dataset'

    return message

message = run_test()
if message != '':
    # Create the email message object
    msg = EmailMessage()
    msg['Subject'] = 'Classify Test'
    msg['From'] = sender_email
    msg['To'] = 'Aaron.Mullen@uky.edu'
    msg.set_content(message)

    try:
        # Connect to the Gmail SMTP server
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()  # Upgrade the connection to a secure one

        # Log in using your email and the App Password
        server.login(sender_email, email_app_password)

        # Send the message
        server.send_message(msg)

        print('Sent email successfully')

    except Exception as e:
        print(f"An error occurred: {e}")
    finally:
        # Always quit the server connection
        if 'server' in locals() and server:
            server.quit()
