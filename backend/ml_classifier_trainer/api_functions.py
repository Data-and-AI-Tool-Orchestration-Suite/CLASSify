import base64

import requests
import configparser
import json
import boto3
import time
import pandas as pd
import os
from time import sleep

config = configparser.ConfigParser()
script_dir = os.path.dirname(os.path.abspath(__file__))
config_filepath = os.path.join(script_dir, 'config.ini')
config.read(config_filepath)
api_key = config.get('API Server', 'dataai_api_key')
#root_url = 'http://localhost:8082/classify'
root_url = 'https://classify.ai.uky.edu'
headers = {'Authorization': f'Bearer {api_key}', 'Accept': 'application/json'}

def startTrainingJob(dataset_path, models_to_train, headers, class_column = 'class'):

    #Make sure filepath exists
    if not os.path.exists(dataset_path):
        return 'Provided filepath does not exist'
    if not dataset_path.endswith('.csv'):
        return 'Provided filepath is not a csv'

    #Upload the dataset
    with open(dataset_path, 'rb') as file:
        files = {'file': file}
        response = requests.post(root_url + '/reports/submit', files=files, headers=headers)

    upload_response = response.text
    try: #Try to get column info
        report_uuid = json.loads(upload_response)['report_uuid']
        column_types = json.loads(upload_response)['column_types']['data_types']
    except:
        try:
            upload_response_json = json.loads(upload_response)
            return upload_response_json['message']
        except:
            return 'Failed to upload initial file (php)'

    #Update actions table with dataset upload
    response = requests.post(root_url + '/actions/update_action',
                             data={'report_uuid': report_uuid, 'action': 'Uploaded dataset'},
                             headers=headers)
    df = pd.read_csv(dataset_path)
    column_result = []
    for key in column_types.keys():  # Get column types and values
        has_missing = df[key].isnull().any()
        if has_missing:
            missing = 'synthetic' #Use synthetic fill by default
        else:
            missing = None
        column_type = {'column': key, 'data_type': column_types[key], 'checked': True, 'missing': missing, 'fill_value': None}
        if key == class_column:
            column_type['class'] = True
        column_result.append(column_type)

    response = requests.post(root_url + '/reports/set-column_changes',
                             data={'report_uuid': report_uuid, 'column_changes': json.dumps(column_result)},
                             headers=headers)  # Change column types

    if not json.loads(response.text)['success']:
        try:
            response_output = json.loads(response.text)
            return response_output['message']
        except:
            return 'Failed to change and save column types (python)'

    response = requests.get(root_url + '/reports/get-ml-opts', params={'unsstate': 1}, headers=headers)  # Get parameters (assume supervised)
    parameters = json.loads(response.text)['parameters']
    args = []
    shap = False #I chose shap and parameter tune as two parameters that can be changed here, more can be added as necessary
    parameter_tune = False
    for key in parameters.keys():
        if key == 'train_group':
            for model in parameters[key]['default']:
                if model in models_to_train:
                    args.append({'name': key, 'value': model})
        else:
            value = parameters[key]['default']
            if not shap and key == 'shap_feature_explainability':
                value = False
            if not parameter_tune and key == 'parameter_tune':
                value = False
            args.append({'name': key, 'value': value})
    args.append({'name': 'report_uuid', 'value': report_uuid})
    args.append({'name': 'class_column', 'value': class_column})
    args.append({'name': 'supervised', 'value': 'True'})
    args.append({'name': 'autodetermineclusters', 'value': 'False'})
    response = requests.post(root_url + '/reports/start-training-job', data={'report_uuid': report_uuid, 'options': json.dumps(args)}, headers=headers)  # Start training
    try:
        response_text = json.loads(response.text)
        if response_text['success']:
            response = requests.post(root_url+'/actions/update_action', data={'report_uuid':report_uuid, 'action':'Submitted training job', 'addl_info':json.dumps({'models': models_to_train})}, headers=headers)
            return 'Successfully began job!', report_uuid
        else:
            return response_text['message']
    except:
        return 'Failed to begin training job'

def checkStatus(filename, headers):
    response = requests.get(root_url + '/reports/get-job-status', params={'filename': filename}, headers=headers)
    try:
        response_json = json.loads(response.text)
        if response_json['success']:
            return response_json['status']
        else:
            return response_json['message']
    except:
        return 'Could not retrieve status'

def getVisualization(filename, image_suffix, headers):
    response = requests.post(root_url + '/reports/download-image', data={'filename':filename, 'image_suffix': image_suffix}, headers=headers)
    try:
        base64_image_data = response.text
        image_binary_data = base64.b64decode(base64_image_data)
        save_filename = filename[:-4] + image_suffix
        with open(os.path.join(script_dir, save_filename), 'wb') as f:
            f.write(image_binary_data)
        return 'Image successfully saved'
    except:
        return 'Could not retrieve image'

if __name__ == '__main__':
    dataset_path = os.path.join(script_dir, 'testing.csv')
    filename = os.path.basename(dataset_path)
    models_to_train = ['randomforest']
    response = startTrainingJob(dataset_path, models_to_train, headers)
    if isinstance(response, tuple):
        while True: #Probably should add some kind of max time limit to this
            status = checkStatus(filename, headers)
            if status == 'Processed':
                print('Job is complete!')
                break
            elif status == 'Processing' or 'Processed' in status: #If it says 1/10 Processed for instance then it is still running
                print('Job is still running!')
            else:
                print(f'Job status is {status}, breaking out of loop')
                break
            sleep(5)

        image_response = getVisualization(filename, '_ModelMetricHeatmap.png', headers)
        print(image_response)
    else:
        print(response)

