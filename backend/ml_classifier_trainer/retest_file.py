import io

from sklearn.metrics import confusion_matrix
from sklearn import metrics
import joblib
import pandas as pd
import boto3
import configparser
from s3transfer import TransferConfig, S3Transfer
from io import StringIO
from charset_normalizer import detect
from urllib.parse import quote
from models import multiclass_specificity, multiclass_npv
import traceback
import shap
from botocore.config import Config

config = configparser.ConfigParser()
config.read('config.ini')

aws_access_key_id = config['S3 Server']['aws_access_key_id']
aws_secret_access_key = config['S3 Server']['aws_secret_access_key']
aws_endpoint_url = config['S3 Server']['aws_endpoint_url']
filepath = config['API Server']['filepath']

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

def getmodelstats(model, X, y):
    test_pred = model.predict(X)
    test_pred_proba = model.predict_proba(X)
    acc = metrics.accuracy_score(y, test_pred)
    kappa = metrics.cohen_kappa_score(y, test_pred)

    if len(set(y)) == 2:
        auc = metrics.roc_auc_score(y, test_pred_proba[:, 1])
        tn, fp, fn, tp = confusion_matrix(y, test_pred).ravel()
        specificity = tn / (tn + fp)
        sensitivity = tp / (tp + fn)

        if tn == 0 and fn == 0:
            npv = 0
        else:
            npv = tn / (tn + fn)  # Negative predictive value
        if tp == 0 and fp == 0:
            ppv = 0
        else:
            ppv = tp / (tp + fp)  # Positive predictive value
        f1score = metrics.f1_score(y, test_pred)
    else:
        auc = metrics.roc_auc_score(y, test_pred_proba, multi_class='ovr')
        specificity = multiclass_specificity(y, test_pred)
        sensitivity = metrics.recall_score(y, test_pred, average="macro")
        ppv = metrics.precision_score(y, test_pred, average='macro')
        npv = multiclass_npv(y, test_pred)
        f1score = metrics.f1_score(y, test_pred, average='macro')
    return sensitivity, specificity, auc, acc, kappa, npv, ppv, f1score, test_pred

def getShap(filename, model, model_name, scaler, class_column, binary, test_X, test_y, predictions):
    dataset_name = filename.rsplit('_', 1)[0]
    shap_file_name = dataset_name + '_shap_rows_' + model_name
    if model_name == 'tabpfn': #Skip tabpfn cause it sucks for shap
        return None
    try:
        S3_CONNECTION['client'].head_object(Bucket='classify', Key=quote(shap_file_name)) #Check if SHAP file exists
        response = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(dataset_name+'_dataset'))
        file_binary_content = response['Body'].read()
        detected_encoding = detect(file_binary_content)['encoding']  # Flexible to different encoding schemas
        file_content = file_binary_content.decode(detected_encoding)
        data = StringIO(file_content)
        original_data = pd.read_csv(data, index_col='index')
        train_X_df = original_data.drop([class_column], axis=1)
        train_X = scaler.transform(train_X_df.values)
        tree_models = ['randomforest', 'xgboost']
        tree_models_binary_only = ['histgradientboosting', 'gradientboosting']
        linear_models = ['logisticregression', 'sgdclassifier']
        if model_name in tree_models or model_name in linear_models or (model_name in tree_models_binary_only and binary):
            ex = shap.Explainer(model, train_X)
        else:
            ex = shap.Explainer(model.predict_proba, train_X)
        if model_name in tree_models or (model_name in tree_models_binary_only and binary):
            shap_all = ex(test_X, check_additivity=False)
        else:
            shap_all = ex(test_X)
        if len(shap_all.values.shape) == 3 and binary:  # If we have three dimensions of SHAP
            shap_per_row = shap_all.values[:, :, 1]
        else:
            shap_per_row = shap_all.values
        shap_all.feature_names = train_X_df.columns.tolist()
        if not binary:
            new_columns = [f'{feature_name}_class_{class_name}' for feature_name in shap_all.feature_names for class_name in model.classes_]
            shap_per_row = shap_per_row.reshape(shap_per_row.shape[0], shap_per_row.shape[1] * shap_per_row.shape[2])
            shap_per_row_df = pd.DataFrame(shap_per_row, columns=new_columns)
        else:
            shap_per_row_df = pd.DataFrame(shap_per_row, columns=shap_all.feature_names)
        shap_per_row_df = shap_per_row_df.round(4)
        shap_per_row_df.index.name = 'Row Number'
        shap_per_row_df['dataset'] = 'new_testset'
        if len(test_y) > 0:
            shap_per_row_df = pd.merge(shap_per_row_df, test_y, left_index=True, right_index=True, how='left')
        if predictions is not None:
            shap_per_row_df['predicted_' + class_column] = predictions
        return shap_per_row_df
    except Exception as e: #Shap must not have been selected or doesn't exist for this model, so skip it
        print(e)
        return None

def readModel(model_filepath, scaler_filepath, test_X, test_y, model_name, test_name):
    results = dict()
    try:
        model_object = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(model_filepath))
        file_content = model_object['Body'].read()
        buffer = io.BytesIO(file_content)
        model = joblib.load(buffer)
        scaler_object = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(scaler_filepath))
        file_content = scaler_object['Body'].read()
        buffer = io.BytesIO(file_content)
        scaler = joblib.load(buffer)
    except:
        print(f'Failed to read {model_name} from storage')
        return None
    test_X = scaler.transform(test_X.values)

    if len(test_y) == 0: #If no test_y, then we want to save predictions, not performance
        predictions = model.predict(test_X)
        results[model_name] = predictions
        # if len(set(predictions)) <= 2:
        #     binary = True
        # else:
        #     binary = False
        if hasattr(model, 'predict_proba'):
            proba = model.predict_proba(test_X)

            if proba.ndim == 1:
                results[f"{model_name}_proba"] = proba
            else:

                num_classes = proba.shape[1]
                if num_classes == 2:
                    # Only two classes => store the first column
                    results[f"{model_name}_proba"] = proba[:, 1]
                else:
                    # More than two classes => store all columns
                    for class_index in range(num_classes):
                        col_name = f"{model_name}_proba_class{class_index}"
                        results[col_name] = proba[:, class_index]
    else:
        # if len(set(test_y)) <= 2:
        #     binary = True
        # else:
        #     binary = False
        sensitivity, specificity, auc, acc, kappa, npv, ppv, f1score, predictions = getmodelstats(model, test_X, test_y)
        parts = test_name.rsplit('_', 2)
        results['dataset'] = parts[0] + '.csv'
        results['model'] = model_name
        results['test_auc'] = auc
        results['test_acc'] = acc
        results['test_sensitivity'] = sensitivity
        results['test_specificity'] = specificity
        results['test_npv'] = npv
        results['test_ppv'] = ppv
        results['test_f1score'] = f1score
    #shap_data = getShap(test_name, model, model_name, scaler, class_column, binary, test_X, test_y, predictions)
    return results#, shap_data


def getTestset(filepath, class_column):
    try:
        response = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(filepath))
        file_binary_content = response['Body'].read()
        detected_encoding = detect(file_binary_content)['encoding']  # Flexible to different encoding schemas
        file_content = file_binary_content.decode(detected_encoding)
        data = StringIO(file_content)
        testset = pd.read_csv(data)

        if 'index' in testset.columns:
            testset = testset.drop(['index'], axis=1)
        if 'Index' in testset.columns:
            testset = testset.drop(['Index'], axis=1)
        if class_column in testset.columns:
            test_y = testset[class_column]
            test_X = testset.drop([class_column], axis=1)
            return test_X, test_y
        else:
            return testset, [] #Return empty test_y
    except:
        return None, None

def retest(model_filepaths, scaler_filepath, testset_filepath, class_column):
    test_X, test_y = getTestset(testset_filepath, class_column)
    if test_X is None:
        print('Failed to retrieve testset from storage')
        return []
    model_results = []
    # shap_filepaths = []
    # if len(model_filepaths) > 1:
    #     multiple_models = True
    # else:
    #     multiple_models = False
    for model_filepath in model_filepaths:
        model_name = model_filepath[:-7]
        model_parts = model_name.split('_')
        model_name = model_parts[len(model_parts) - 2]
        results = readModel(model_filepath, scaler_filepath, test_X, test_y, model_name, testset_filepath)
        if results is not None:
            model_results.append(results)
        # if shap_data is not None:
        #     shap_filepath = filepath+'results/'+testset_filepath+'_shap_rows_'+model_name+'.csv'
        #     shap_data.to_csv(shap_filepath, index_label='Row Number')
        #     shap_filepaths.append(shap_filepath)
    if len(test_y) == 0:
        model_results = {key: value for d in model_results for key, value in d.items()}
    results_df = pd.DataFrame(model_results)
    results_filepath = testset_filepath + '_results.csv'
    output_file = filepath+'results/'+results_filepath
    results_df.to_csv(output_file, index_label='testset_index')
    #shap_filepaths.append(output_file)
    return [output_file]

