import io

import flask
import time

import numpy as np
from clearml import Task, Dataset
import os
from flask_cors import CORS
from matplotlib import patches

from utils import *
import requests
import json
import shutil
import configparser
from retest_file import retest
import pandas as pd
import boto3
from s3transfer import TransferConfig, S3Transfer
from io import StringIO, BytesIO
import re
from sklearn.experimental import enable_iterative_imputer
from sklearn.impute import IterativeImputer
from charset_normalizer import detect
from urllib.parse import quote, unquote
from functools import wraps
import hmac
from botocore.config import Config

app = flask.Flask("ML Classifier Trainer")
app.json.sort_keys = False
CORS(app)

template_task = '3af5915b2fd94f5dbb59f643d0ac16ac'

config = configparser.ConfigParser()
config.read('config.ini')
queue = config.get('API Server', 'queue')
server_ip = config.get('API Server', 'api_ip')
server_port = config.get('API Server', 'website_port')
server_root_url = config.get('API Server', 'root_url')
api_port = config.get('API Server', 'api_port')
auth = config.get('API Server', 'auth')
filepath = config.get('API Server', 'filepath') #This will allow dev and main to be coded the same
queue = config.get('API Server', 'queue')
EXPECTED_API_KEY = config.get('API Server', 'api_key')

aws_access_key_id = config['S3 Server']['aws_access_key_id']
aws_secret_access_key = config['S3 Server']['aws_secret_access_key']
aws_endpoint_url = config['S3 Server']['aws_endpoint_url']

def s3_connect(aws_endpoint_url, aws_access_key_id, aws_secret_access_key):
	timeout_config = Config(
		connect_timeout=10,
		read_timeout=30,
		retries={'max_attempts':3}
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


def apiKey_required(f):
	@wraps(f)
	def decorated_function(*args, **kwargs):
		if EXPECTED_API_KEY is None:
			app.logger.error("API key configuration error on server.")
			return flask.jsonify({"error": "Server configuration error regarding API key"}), 500

		auth_header = flask.request.headers.get('Authorization')
		if not auth_header:
			return flask.jsonify({"error": "Authorization header is missing"}), 401

		parts = auth_header.split()

		if parts[0].lower() != 'bearer':
			return flask.jsonify({"error": "Authorization header must start with Bearer"}), 401
		elif len(parts) == 1:
			return flask.jsonify({"error": "Token not found after Bearer"}), 401
		elif len(parts) > 2:
			return flask.jsonify({"error": "Authorization header must be Bearer token"}), 401

		received_api_key = parts[1]

		# Timing attack resistant comparison
		if hmac.compare_digest(received_api_key, EXPECTED_API_KEY):
			return f(*args, **kwargs)  # Proceed to the route function
		else:
			return flask.jsonify({"error": "Invalid API key"}), 401

	return decorated_function

def checkIfNewTask():
	try:
		Task.get_task(task_id=template_task)
		return False
	except:
		return True

def enqueue_task(task_id):
	is_successful = False
	try:
		task = Task.get_task(task_id=task_id)
	except Exception as e:
		# task not found create one
		print('creating new task')
		task = Task.create(project_name='ml_classifier_trainer', task_name='grouptrain-' + str(time.time()),
					   add_task_init_call=False)


	if task.id is not None:
		Task.enqueue(task=task, queue_name=queue)
		is_successful = True

	return is_successful

def is_scientific_notation(value):
	pattern = r'^[+-]?\d+(\.\d+)?[eE][+-]?\d+$'
	return re.match(pattern, value) is not None

@app.route("/train", methods=["POST"])
@apiKey_required
def train():
	global template_task
	# after request starts training, so there isn't timeout problem with request
	print('Starting training')

	### enqueue task in clearml ###
	#if checkIfNewTask():
	print('New task, starting initial training for template')
	task = Task.create(project_name='ml_classifier_trainer', task_name='grouptrain-'+str(time.time()),
					   add_task_init_call=False)
	#task_id = task.id
	template_task = task.id
	#task_id = start_training()

	data = flask.request.json
	filename = data['filename']
	outfilename = filename[:-4]
	options = data['options']
	args = {}

	for opt in options:
		if opt['name'] == 'train_group':
			try:
				args[opt['name']].append(opt['value'])
			except:
				args[opt['name']] = [opt['value']]
		else:
			try:
				if '.' in opt['value'] or is_scientific_notation(opt['value']):
					args[opt['name']] = float(opt['value'])
				elif opt['value'] == 'True':
					args[opt['name']] = True
				elif opt['value'] == 'False':
					args[opt['name']] = False
				else:
					args[opt['name']] = int(opt['value'])
			except:
				args[opt['name']] = opt['value']
	args['synthesize_output_path'] = filepath+'results/'
	args['dataset_path'] = filepath+'uploaded_reports/' + filename

	args['disable_model_save'] = False
	args['model_output_uri'] = "https://clearml.ai.uky.edu:8008/"
	args['model_results_path'] = filepath+"results/" + outfilename + "_results.json"
	args['model_report_path'] = filepath+"results/" + outfilename + "_report.csv"
	args['n_jobs'] = os.cpu_count()
	args['max_features'] = ['auto', 'sqrt']
	args['min_samples_split'] = [2, 5, 10]
	args['min_samples_leaf'] = [1, 2, 4]
	args['bootstrap'] = [True, False]
# add unsupervised args
	args = dotdict(args)

	update_data = {
		'report_uuid': args['report_uuid'],
		'status': 'Processing',
		'report_file': 'results/' + outfilename + '_report.csv',
		'results_file': 'results/' + outfilename + '_results.json',
		'auth': auth
	}
	status = requests.post("http://" + server_ip + ":" + server_port + server_root_url + "/reports/update-processing", data=update_data,
						   headers={'Authorization': f'Bearer {EXPECTED_API_KEY}', 'Accept': 'application/json'})

	print('Starting ClearML Task')
	task.set_parameters(args)

	enqueue_task(template_task)

	return flask.jsonify({'success': True, 'message': 'Starting training', 'task_id':template_task})

@app.route("/update_training", methods=["POST"])
@apiKey_required
def update_training():
	completed = flask.request.form.get('completed')
	total = flask.request.form.get('total')
	report_id = flask.request.form.get('report_uuid')
	message = str(completed)+"/"+str(total)+" Processed"
	update_data = {
		'report_uuid': report_id,
		'status': message,
		'auth': auth
	}
	status = requests.post("http://" + server_ip + ":" + server_port + server_root_url+"/reports/update-processing", data=update_data, headers={'Authorization': f'Bearer {EXPECTED_API_KEY}', 'Accept': 'application/json'})
	return flask.jsonify({'success': True, 'message': message})


@app.route("/finished_training", methods=["POST"])
@apiKey_required
def finished_training():

	task_id = flask.request.form.get('task_id')
	args = json.loads(flask.request.form.get('args'))
	time = float(flask.request.form.get('time'))

	models = args['train_group']
	results_path = args['model_report_path']
	dataset_path = args['dataset_path']
	filename = dataset_path.rsplit('/', 1)[-1]
	filename_no_ext = filename[:-4]
	user_uuid = filename_no_ext.rsplit('_', 1)[-1]
	report_uuid = args['report_uuid']
	get_report_id_response = requests.get("http://"+server_ip+":"+server_port+server_root_url+"/reports/report-exists", params={'report_uuid':report_uuid}, headers={'Authorization': f'Bearer {EXPECTED_API_KEY}', 'Accept': 'application/json'})
	report_id_response = json.loads(get_report_id_response.text)
	if not report_id_response['success']: #Report was not found, then it must have been deleted already
		key = filename_no_ext
		bucket_name = 'classify'
		try:
			paginator = S3_CONNECTION['client'].get_paginator('list_objects')

			page_iterator = paginator.paginate(Bucket='classify', Prefix=quote(key))
			objects_to_delete = []
			for page in page_iterator:
				for file in page['Contents']:
					objects_to_delete.append(file['Key'])


			for object in objects_to_delete:
				delete_response = S3_CONNECTION['client'].delete_object(
					Bucket=bucket_name,
					Key=object
				)
			return flask.jsonify({'success': True, 'message': 'Dataset was already deleted'})
		except Exception as e:
			return flask.jsonify({'success': False, 'message': str(e)})
	modify_action = requests.post("http://"+server_ip+":"+server_port+server_root_url+"/actions/modify_action", data={'report_uuid':report_uuid,
																											   'action': 'Submitted training job', 'user_uuid': user_uuid,
																											   'notes_update': json.dumps({'time': round(time, 1)})},
								  headers={'Authorization': f'Bearer {EXPECTED_API_KEY}', 'Accept': 'application/json'})

	try:
		S3_CONNECTION['client'].download_file('classify', quote(filename_no_ext+'_results'), results_path)
	except:
		pass

	path = results_path.rsplit('_', 1)[0]
	try:
		S3_CONNECTION['client'].download_file('classify', quote(filename_no_ext + '_output_log'), path+'_output.txt')
	except:
		pass

	# try:
	# 	S3_CONNECTION['client'].download_file('classify', quote(filename_no_ext + '_logisticregression_odds_ratio'), path+'_logisticregression_odds_ratio.csv')
	# except:
	# 	pass

	path_parts = path.rsplit('/', 2)
	path_parts[-2] = 'visualizations'
	image_path = '/'.join(path_parts)

	for model in models: #Get model files
		# joblib_file_name = model + '_model.joblib'
		# try:
		# 	S3_CONNECTION['client'].download_file('classify', quote(filename_no_ext + '_' + joblib_file_name), path + '_' + joblib_file_name)
		# except:
		# 	pass
		try:  # Download ROC for each model
			S3_CONNECTION['client'].download_file('classify', quote(filename_no_ext + '_ROC_' + model), image_path + '_ROC_' + model + '.png')
		except:
			pass
		try:  # Download clusters for each model
			S3_CONNECTION['client'].download_file('classify', quote(filename_no_ext + '_ModelTrainCluster_' + model), image_path + '_ModelTrainCluster_' + model + '.png')
		except:
			pass
		if 'shap_feature_explainability' in args.keys() and args['shap_feature_explainability']: #Get beeswarm files at the same time
			image_ext = '_SHAP_' + model
			bucket_name = 'classify'
			prefix = quote(filename_no_ext + image_ext)
			try:
				response = S3_CONNECTION['client'].list_objects_v2(Bucket=bucket_name, Prefix=prefix)
				try:
					if 'Contents' in response:
						for obj in response['Contents']:
							file_key = obj['Key']  # Get the object key (filename)
							local_file_path = image_path + unquote(file_key)[len(path_parts[-1]):] + '.png'  # Modify this if needed


							# Download the file
							S3_CONNECTION['client'].download_file(bucket_name, file_key, local_file_path)

				except:
					pass
			except:
				pass
	# try:
	# 	S3_CONNECTION['client'].download_file('classify', quote(filename_no_ext + '_scaler.joblib'), path + '_scaler.joblib')
	# except:
	# 	pass


	# Get pictures
	image_exts = ['_ModelMetricHeatmap.png',
				  '_ModelMetricHeatmapMulticlass.png', '_SHAPHeatmap.png',
				  '_FeatureMetricHeatmap.png', '_FeatureMetricHeatmapMulticlass.png', '_TrueFalseRates.png',
				  '_TrainTestCV.png', '_BestScore.png', '_ROC_curve.png']
	for image_ext in image_exts:
		try:
			S3_CONNECTION['client'].download_file('classify', quote(filename_no_ext + image_ext[:-4]), image_path + image_ext)
		except:
			pass


	update_data = {
		'report_uuid': report_uuid,
		'status': 'Processed',
		'auth': auth
	}
	status = requests.post("http://"+server_ip+":"+server_port+server_root_url+"/reports/update-processing", data=update_data, headers={'Authorization': f'Bearer {EXPECTED_API_KEY}', 'Accept': 'application/json'})
	return flask.jsonify({'success': True, 'message': 'Got task id'})

@app.route("/get_class_column_values", methods=["GET"])
@apiKey_required
def getClassColumnValues():
	key = flask.request.args.get('filename')
	class_column = flask.request.args.get('class_column')

	try:
		file_obj = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(key[:-4]+'_dataset'))
		file_binary_content = file_obj['Body'].read()
		detected_encoding = detect(file_binary_content)['encoding']  # Flexible to different encoding schemas
		response_content = file_binary_content.decode(detected_encoding)
		response_buffer = StringIO(response_content)
		dataset = pd.read_csv(response_buffer)

		unique_classes = dataset[class_column].unique().tolist()

		return flask.jsonify({'values':unique_classes, 'success':True})

	except Exception as e:
		return flask.jsonify({'error':'File not found!', 'success':False})

def createMappingColumn(dataset, class_column, mapping):
	if class_column + '_mapping' in dataset.columns:
		suffix = 0
		while True:  # This prevents the INCREDIBLY UNLIKELY case that somebody already uses this naming schema for their existing columns
			if class_column + f'_mapping_feature_{suffix}' not in dataset.columns:
				dataset = dataset.rename(
					columns={class_column + '_mapping': class_column + f'_mapping_feature_{suffix}'})
				break
	dataset = dataset.rename(columns={class_column: class_column + '_mapping'})
	dataset[class_column] = dataset[class_column + '_mapping'].map(mapping)
	return dataset


@app.route("/set_class_column_mapping", methods=["POST"])
@apiKey_required
def setClassColumnMapping():
	key = flask.request.json['filename']
	mapping = flask.request.json['mapping']
	class_column = flask.request.json['class_column']
	mapping = {key: int(value) for key, value in mapping.items()}

	try:
		file_obj = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(key[:-4]+'_dataset'))
		file_binary_content = file_obj['Body'].read()
		detected_encoding = detect(file_binary_content)['encoding']  # Flexible to different encoding schemas
		response_content = file_binary_content.decode(detected_encoding)
		response_buffer = StringIO(response_content)
		dataset = pd.read_csv(response_buffer)

		dataset = createMappingColumn(dataset, class_column, mapping)

		csv_buffer = StringIO()
		dataset.to_csv(csv_buffer, index=False)
		response = S3_CONNECTION['client'].put_object(Body=csv_buffer.getvalue(), Bucket='classify', Key=quote(key[:-4] + '_dataset'))

		return flask.jsonify({'success':True})

	except Exception as e:
		return flask.jsonify({'error':'File not found!', 'success':False})

@app.route("/download-dataset", methods=["GET"])
@apiKey_required
def download_dataset():
	key = flask.request.args.get('filename')
	if '.' in key and not key.endswith('.joblib'):
		key = key[:key.rfind('.')]

	try:
		file_obj = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(key))
		file_data = file_obj['Body'].read()

		file_stream = BytesIO(file_data)

		response = flask.make_response(flask.send_file(file_stream, as_attachment=True, download_name=key))
		response.headers["Content-Disposition"] = f"attachment; filename={key}"

		return response

	except Exception as e:
		return flask.jsonify({'error':'File not found!'})

@app.route("/download-shap-dataset", methods=["GET"])
@apiKey_required
def download_shap_dataset():
	key = flask.request.args.get('filename')

	try:
		file_obj = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(key))
		file_data = file_obj['Body']
		df = pd.read_csv(file_data, index_col='Row Number')

		predicted_columns = df.columns.str.startswith('predicted_')
		predicted_column = df.columns[predicted_columns][-1]
		class_column = predicted_column[10:]
		df = df[['dataset', class_column, predicted_column]]
		if df[predicted_column].dtype == 'float64':
			df[predicted_column] = df[predicted_column].astype('Int64')

		csv_string_data = df.to_csv()
		output_stream = BytesIO(csv_string_data.encode('utf-8'))

		response = flask.make_response(flask.send_file(output_stream, as_attachment=True, download_name=key))
		response.headers["Content-Disposition"] = f"attachment; filename={key}"

		return response

	except Exception as e:
		return flask.jsonify({'error':'File not found!'})

@app.route("/download-shap-row-graph", methods=["GET"])
@apiKey_required
def download_shap_row_graph():
	import matplotlib.pyplot as plt
	key = flask.request.args.get('filename')
	row_num = flask.request.args.get('row_num')
	train_test = flask.request.args.get('train_test')
	model_name = key.rsplit('_', 1)[1]

	try:
		file_obj = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(key))
		file_data = file_obj['Body']
		df = pd.read_csv(file_data, index_col='Row Number')

		dataset_name = key.split('_shap_rows', 1)[0] + '_dataset'
		file_obj = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(dataset_name))
		file_data = file_obj['Body']
		original_dataset = pd.read_csv(file_data, index_col='index')
		original_dataset_row = original_dataset.loc[int(row_num)]

		predicted_columns = df.columns.str.startswith('predicted_')
		predicted_column = df.columns[predicted_columns][-1]
		class_column = predicted_column[10:]

		num_classes = len(df[class_column].unique())
		if num_classes > 2:
			multiclass = True
		else:
			multiclass = False

		#pattern = re.compile(re.escape('_class_') + r'(\d+)$')
		pattern = re.compile(re.escape('_class_') + r'(.*)$')
		columns_to_check = df.columns.difference(['dataset', class_column, predicted_column])
		matches = columns_to_check.to_series().str.contains(pattern)
		if matches.all():
			multiclass_special = True #The multiclass SHAP models that actually work as intended
		else:
			multiclass_special = False
		df = df[df['dataset'] == train_test] #Limit to the appropriate train/test set to avoid index conflicts
		row = df.loc[int(row_num)] #This probably wont work if the user uploads an index column without integer type
		class_label = row[predicted_column]
		if pd.isnull(class_label):
			class_label = row[class_column]
		else:
			if isinstance(class_label, float):
				class_label = int(class_label)
		if multiclass:
			if multiclass_special:
				extracted_classes = df.columns.str.extract(pattern)
				coerced_series = pd.to_numeric(extracted_classes.squeeze(), errors='coerce')
				is_naturally_numeric = (extracted_classes.squeeze().notna() & coerced_series.isna()).any() == False
				if is_naturally_numeric:
					mask = (coerced_series == class_label).fillna(False)
				else:
					mask = (extracted_classes.squeeze() == class_label).fillna(False)
				matching_columns = df.columns[mask]

				row = row[matching_columns]
				row.index = row.index.str.split('_class_').str[0]
			else:
				row = row.drop(labels=[class_column, predicted_column, 'dataset'])
		else:
			row = row.drop(labels=[class_column, predicted_column, 'dataset'])

		plot_df = row.to_frame(name='shap_value')
		plot_df = pd.merge(plot_df, original_dataset_row.to_frame(name='feature_value'), left_index=True, right_index=True, how='left')

		def round_if_numeric(value, decimal_places):
			try:
				if isinstance(value, np.bool_):
					return str(value)
				elif isinstance(value, np.int64):
					return int(value)
				else:
					numeric_value = float(value)
					return round(numeric_value, decimal_places)
			except (ValueError, TypeError):
				return value

		plot_df['feature_value'] = plot_df['feature_value'].apply(lambda x: round_if_numeric(x, 3))

		max_display = 15

		# Sort by the absolute SHAP value to show the most impactful features
		plot_df['abs_shap'] = plot_df['shap_value'].abs()
		plot_df = plot_df.sort_values(by='abs_shap', ascending=False)
		plot_df = plot_df.reset_index()

		if len(plot_df) > max_display: #Average together least helpful rows
			plot_df_extra = plot_df.iloc[max_display:]
			numeric_columns = [col for col in plot_df_extra.columns if col != 'index' and col != 'feature_value']
			for col in numeric_columns:
				plot_df_extra[col] = pd.to_numeric(plot_df_extra[col])
			numeric_means = plot_df_extra.select_dtypes(include=np.number).mean()
			numeric_means['index'] = f'Avg. of {len(plot_df_extra)} other columns'
			plot_df = plot_df[~plot_df['index'].isin(plot_df_extra['index'])]
			plot_df.loc[max(plot_df.index)+1] = numeric_means

		# Reverse the order for plotting (so most impactful is at the top)
		plot_df = plot_df.iloc[::-1].reset_index(drop=True)

		# --- 2. Create the Plot using Matplotlib ---

		# Define colors
		positive_color = '#28A745'  # Green for positive SHAP values
		negative_color = '#DC3545'  # Red for negative SHAP values

		# Determine the y-position for each feature
		y_pos = np.arange(len(plot_df))

		# Create the figure and axes
		fig, ax = plt.subplots(figsize=(8, len(plot_df) * 0.5))

		# Create horizontal bars (the body of the arrows)
		ax.barh(y_pos, plot_df['shap_value'],
				color=[positive_color if x > 0 else negative_color for x in plot_df['shap_value']])

		# --- Add Text Labels (with improved positioning) ---
		# Find the maximum absolute shap value to set a dynamic threshold for label placement
		max_abs_shap = plot_df['shap_value'].abs().max()
		# Define a dynamic offset for placing text outside the bar
		text_offset = max_abs_shap * 0.02
		# Define a threshold to decide when to place text inside vs outside
		text_placement_threshold = max_abs_shap * 0.2

		for i, row in plot_df.iterrows():
			shap_val = row['shap_value']
			display_text = f'{shap_val:+.3f}'.replace('+0.000', '<0.001').replace('-0.000', '>-0.001')

			# Determine position and alignment based on bar size
			if abs(shap_val) > text_placement_threshold:
				# Bar is large enough, place text inside
				# Position text near the tip, aligned inwards
				x_pos = shap_val - (np.sign(shap_val) * text_offset)
				ha = 'right' if shap_val > 0 else 'left'
				text_color = 'white'
			else:
				# Bar is small, place text outside
				# Position text just past the tip, aligned outwards
				x_pos = shap_val + (np.sign(shap_val) * text_offset)
				# Handle the case of a zero value
				if shap_val == 0: x_pos = text_offset
				ha = 'left' if shap_val >= 0 else 'right'
				text_color = 'black'

			ax.text(x_pos,
					y_pos[i],
					display_text,
					va='center',
					ha=ha,
					fontsize=9,
					color=text_color,
					fontweight='bold')
		# --- Format the Plot ---
		# Set y-axis labels to be the feature name and value
		y_labels = [
			f"{row['index']}" if pd.isna(row['feature_value']) or (row['index'].startswith('Avg. of') and i == 0)
			else f"{row['index']} ({row['feature_value']})"
			for i, (index, row) in enumerate(plot_df.iterrows())
		]
		ax.set_yticks(y_pos)
		ax.set_yticklabels(y_labels, fontsize=11)

		# Remove plot frame/spines for a cleaner look
		ax.spines['right'].set_visible(False)
		ax.spines['top'].set_visible(False)
		ax.spines['left'].set_visible(False)

		# Set x-axis line and tick parameters
		ax.axvline(x=0, color='gray', linestyle='-', linewidth=0.8)
		ax.tick_params(axis='x', which='both', bottom=True, top=False, labelbottom=True)
		ax.tick_params(axis='y', length=0)  # Hide y-axis ticks

		min_shap = plot_df['shap_value'].min()
		max_shap = plot_df['shap_value'].max()
		data_range = max_shap - min_shap

		# Add 15% padding to left side to avoid overlap with feature names
		padding = data_range * 0.15
		ax.set_xlim(min_shap - padding, max_shap + padding)

		ax.set_xlabel(f"Impact on {model_name} output (SHAP value)", fontsize=12)
		title = f"Feature Impact on Prediction- Row {row_num}"
		if multiclass:
			title = title + f" (for Class {class_label})"
		ax.set_title(title)

		xlim = ax.get_xlim()
		y_pos_text = -2
		ax.xaxis.labelpad = 24 #Add padding so labels can go above it

		# Define the text for the legend with Unicode arrows
		if multiclass:
			positive_text = f"Influences model to predict '{class_label}' \u2192"  # Right arrow
			negative_text = f"\u2190 Influences model to not predict '{class_label}'"  # Left arrow
		else:
			if class_column+'_mapping' in original_dataset.columns: #Get the correct mapping of 1/0 to the class labels
				df_mappings = original_dataset[[class_column, class_column + '_mapping']].drop_duplicates()
				mappings = df_mappings.set_index(class_column)[class_column + '_mapping'].to_dict() #It should be safe to assume 0 and 1 exist as keys here
				positive_text = f"Influences model to predict '{mappings[1]}' \u2192"  # Right arrow
				negative_text = f"\u2190 Influences model to predict '{mappings[0]}'"  # Left arrow
			else:
				positive_text = f"Influences model to predict '1' \u2192"  # Right arrow
				negative_text = f"\u2190 Influences model to predict '0'"  # Left arrow

		# Place negative influence text on the left
		ax.text(xlim[0], y_pos_text - 0.4, negative_text, ha='left', va='center', fontsize=10, color='#444444')

		# Place positive influence text on the right
		ax.text(xlim[1], y_pos_text, positive_text, ha='right', va='center', fontsize=10, color='#444444')

		plt.tight_layout()

		img_buffer = io.BytesIO()
		fig.savefig(img_buffer, format='png', bbox_inches='tight', dpi=150)
		img_buffer.seek(0)  # Rewind the buffer to the beginning

		# IMPORTANT: Close the figure to free up memory on the server
		plt.close(fig)

		# 4. Send the buffer's content as a file in the HTTP response
		return flask.send_file(
			img_buffer,
			mimetype='image/png',
			as_attachment=False,  # Set to True if you want to force download instead of display
			download_name='feature_impact_plot.png'
		)

	except Exception as e:
		print(e)
		return flask.jsonify({'error':'File not found!'})

@app.route("/get-associated-files", methods=["GET"])
@apiKey_required
def get_associated_files():
	try:
		dataset_name = flask.request.args.get('filename')[:-4]
		paginator = S3_CONNECTION['client'].get_paginator('list_objects')
		page_iterator = paginator.paginate(Bucket='classify', Prefix=quote(dataset_name))
		associated_files = []
		for page in page_iterator:
			for file in page['Contents']:
				associated_files.append(file['Key'])

		return flask.jsonify({'success': True, 'file_keys':associated_files})
	except Exception as e:
		return flask.jsonify({'success': False, 'file_keys':[], 'message':str(e)})


@app.route("/retest_model", methods=["POST"])
@apiKey_required
def retest_model():
	files = flask.request.json['filenames']
	testset_name = flask.request.json['testset']
	class_column = flask.request.json['class_column']
	#filenames = []
	# for file in files:
	# 	filename = file.rsplit('/', 1)[-1]
	# 	filename = filepath+'results/'+filename
	# 	filenames.append(filename)
	scaler = files[0]
	parts = scaler.rsplit('_', 2)
	parts[-2] = 'scaler.joblib'
	parts = parts[:-1]
	scaler = '_'.join(parts)
	try:
		results_files = retest(files, scaler, testset_name, class_column)
		return flask.jsonify({'success': True, 'message':results_files})
	except Exception as e:
		if 'features, but MinMaxScaler is expecting' in str(e) or 'features, but StandardScaler is expecting' in str(e):
			numbers = list(map(int, re.findall(r'\d+', str(e))))
			if len(numbers) > 2:
				return flask.jsonify({'success': False, 'message': str(e)})
			else:
				return flask.jsonify({'success': False, 'message': f'Uploaded test set has {numbers[0]} features, but original training set had {numbers[1]} features.'})
		return flask.jsonify({'success': False, 'message': str(e)})


@app.route("/get_parameters", methods=["POST"])
@apiKey_required
def get_parameters():

	task_id = flask.request.json['task_id']
	task = Task.get_task(task_id)
	parameters = task.get_parameters_as_dict()['General']
	return flask.jsonify({'success': True, 'parameters':json.dumps(parameters)})

@app.route("/delete_dataset", methods=["POST"])
@apiKey_required
def delete_dataset():
	filename = flask.request.json['filename']
	uuid = flask.request.json['uuid']
	original_filename = flask.request.json['original_filename']
	o_key = original_filename[:-6]  # Remove the _o
	filename = filename[:-4]
	key = filename + '_' + uuid
	bucket_name = 'classify'
	try:
		paginator = S3_CONNECTION['client'].get_paginator('list_objects')
		page_iterator = paginator.paginate(Bucket='classify', Prefix=quote(key))
		objects_to_delete = []
		for page in page_iterator:
			if 'Contents' in page:
				for file in page['Contents']:
					objects_to_delete.append(file['Key'])
			else:
				return flask.jsonify({'success': True, 'message': 'No files found in S3 to delete.'})
	except:
		return flask.jsonify({'success': True, 'message': 'No files found in S3 to delete.'})

	#We need to check and see if copies of this dataset still exist before we delete the _o file
	try:
		S3_CONNECTION['client'].head_object(Bucket='classify', Key=quote(original_filename[:-4] + '_' + uuid + '_dataset'))
		o_file_exists = True
	except:
		o_file_exists = False
	if o_file_exists:
		page_iterator = paginator.paginate(Bucket='classify', Prefix=quote(o_key))
		count = 0
		for page in page_iterator:
			for file in page['Contents']:
				if file['Key'].endswith(uuid+'_dataset'):
					count += 1
		if count == 2: #If there are no more datasets (in addition to the one we are already deleting and the _o one)
			objects_to_delete.append(quote(original_filename[:-4]) + '_' + uuid + '_dataset')
	try:
		for object in objects_to_delete:
			delete_response = S3_CONNECTION['client'].delete_object(
				Bucket=bucket_name,
				Key=object
			)
	except:
		return flask.jsonify({'success': False, 'message': 'Failed to delete files'})
	return flask.jsonify({'success': True, 'message': 'Deleted report'})

@app.route("/copy_dataset", methods=["POST"])
@apiKey_required
def copy_dataset():
	og_filename = flask.request.json['original_filename'] # this line was changed. need to create the _o file in S3
	filename = flask.request.json['filename']
	uuid = flask.request.json['uuid']
	og_filename = og_filename[:-4]+'_'+uuid+'_dataset'
	filename = filename[:-4]
	try:
		S3_CONNECTION['client'].head_object(Bucket='classify', Key=quote(filename+'_'+uuid+'_dataset'))
		suffix = 1
		notFound = True
		while notFound:
			new_filename = filename+'_'+str(suffix)+'_'+uuid
			new_filename_no_uuid = filename+'_'+str(suffix)
			if len(filename+'_'+str(suffix)) > 100:
				return flask.jsonify({'success': False, 'message': 'File can not be duplicated due to exceeding maximum file name length.'})
			try:
				S3_CONNECTION['client'].head_object(Bucket='classify', Key=quote(new_filename+'_dataset'))
				suffix += 1
			except:
				notFound = False
				try:
					#DON'T ENCODE THE SOURCE KEY! I HAVE NO IDEA WHY!
					try:
						S3_CONNECTION['client'].head_object(Bucket='classify', Key=quote(og_filename))
						S3_CONNECTION['client'].copy_object(Bucket='classify', Key=quote(new_filename+'_dataset'), CopySource={'Bucket':'classify', 'Key':og_filename})
					except: #If _o file is not in storage, copy based on other file (For legacy jobs)
						S3_CONNECTION['client'].copy_object(Bucket='classify', Key=quote(new_filename + '_dataset'), CopySource={'Bucket': 'classify', 'Key': filename+'_'+uuid+'_dataset'})
				except:
					return flask.jsonify({'success': False, 'message': 'Failed to duplicate file. Likely, you need to remove unusual characters from filename.'})

	except:
		return flask.jsonify({'success': False, 'message': 'Original file no longer exists in storage.'})

	return flask.jsonify({'success': True, 'message': new_filename_no_uuid+'.csv'})

@app.route("/upload_testset", methods=["POST"]) #Function for uploaded testset
@apiKey_required
def upload_testset():
	file = flask.request.files['file']
	file_binary_content = file.read()
	detected_encoding = detect(file_binary_content)['encoding']  # Flexible to different encoding schemas
	file_content = file_binary_content.decode(detected_encoding)
	data = StringIO(file_content)
	df = pd.read_csv(data)
	filename = flask.request.form['filename']
	filename = filename[:-4]
	data_types = flask.request.form['data_types']
	retest = flask.request.form['retest']
	if retest == 'true':
		retest = True
	else:
		retest = False
	bucket_name = 'classify'
	data_types = sorted(json.loads(data_types), key=lambda x: x['data_type'] != 'categorical')  # Handle categorical variables first (so that imputing works)
	training_columns = [d['column'] for d in data_types if d['column'] != 'index']
	dropped_columns = [d['column'] for d in data_types if not d['checked']]
	class_column = None
	for item in data_types:
		if 'class' in item:
			class_column = item.get('column')
			break
	if class_column == None:
		return flask.jsonify({'success': False, 'message': 'No class column found'}) #Not sure this is possible to be reached but just to be safe
	df = df[[col for col in df.columns if col in training_columns]] #Ensure that any extra columns are dropped from test set
	missing_columns = [col for col in training_columns if col not in df.columns and col not in dropped_columns] #If test set is missing columns, notify user
	new_missing_columns = []
	retest_no_class = False
	if retest:
		if class_column in missing_columns:
			missing_columns.remove(class_column)
			retest_no_class = True
	if len(missing_columns) > 0:
		return flask.jsonify({'success': False, 'message': 'Testset is missing columns '+', '.join(missing_columns)})
	for column_name in df.columns: #Iterate through columns first and convert to booleans if necessary
		if df[column_name].isnull().any():  # Do type conversions for testset
			temp_column = df[column_name].dropna().astype(str)
			if temp_column.str.lower().isin(['yes', 'no']).all():
				df[column_name] = df[column_name].astype(str).str.lower().map({'yes': 1, 'no': 0})
			elif temp_column.str.lower().isin(['true', 'false']).all():
				df[column_name] = df[column_name].astype(str).str.lower().map({'true': 1, 'false': 0})
		else:
			if df[column_name].astype(str).str.lower().isin(['yes', 'no']).all():  # If only yes and no, convert to boolean
				df[column_name] = df[column_name].astype(str).str.lower().map({'yes': 1, 'no': 0})
			elif df[column_name].astype(str).str.lower().isin(['true', 'false']).all():
				df[column_name] = df[column_name].astype(str).str.lower().map({'true': 1, 'false': 0})
	for row in data_types:
		column_name = row['column']
		if retest_no_class and column_name == class_column:
			continue
		if column_name == 'index' and column_name not in df.columns:
			df.index.name = 'index'
			continue
		elif column_name == 'index' and column_name in df.columns:
			df = df.set_index(column_name)
			continue
		if not row['checked']:
			if column_name in df.columns:
				df = df.drop([column_name], axis=1)
		else:
			if row['missing'] == 'constant':
				fill_value = row['fill_value']
				try:
					df[column_name] = df[column_name].fillna(fill_value)
				except:
					return flask.jsonify({'success': False, 'message': 'Cannot fill column ' + column_name + ' with value ' + str(fill_value)})
			elif row['missing'] == 'drop':
				df = df.dropna(subset=[column_name])
			elif row['missing'] == 'synthetic':
				if row['data_type'] == 'categorical':  # Can't impute categorical, so just use most common category
					df[column_name] = df[column_name].fillna(df[column_name].mode()[0])
				else:
					columns = df.columns
					missing_indices = df.isna().stack()[df.isna().stack()].index.tolist()
					new = IterativeImputer().fit_transform(df)  # Fill missing values with imputed synthetic data
					if len(columns) != len(new[0]):
						return flask.jsonify({'success': False, 'message': 'Cannot synthetically fill columns with no real values.'})
					df = pd.DataFrame(new, columns=columns)
					for df_row, col in missing_indices:
						if col != column_name:
							df.at[df_row, col] = np.nan
			else:
				if df[column_name].isnull().any(): #No missing values in original dataset, but missing values here
					df = df.dropna(subset=[column_name]) #Drop rows by default
					new_missing_columns.append(column_name)

			try:
				if row['data_type'] == 'float' or row['data_type'] == 'bool':
					df[column_name] = df[column_name].astype(row['data_type'])
				elif row['data_type'] == 'integer':
					df[column_name] = df[column_name].round().astype(int)
				else:  # Must be categorical
					new_columns = row['categories']
					unexpected_categories = [cat for cat in df[column_name].unique().tolist() if cat not in new_columns]
					if len(unexpected_categories) > 0:
						return flask.jsonify({'success': False, 'message': 'Column ' + column_name + ' has unexpected categories ' + str(
												  unexpected_categories) + '. Testset cannot contain additional categories.'})
					if not 'class' in row:
						column_ratio = len(df[column_name].unique()) / len(df[column_name])
						if column_ratio <= 0.1:  # Somewhat arbitrary threshold that can be tweaked
							one_hot_encoded = pd.get_dummies(df[column_name])
							one_hot_encoded = one_hot_encoded.add_prefix(column_name + '_')
							for col in new_columns:
								if f"{column_name}_{col}" not in one_hot_encoded.columns:
									one_hot_encoded[f"{column_name}_{col}"] = False
							df = pd.concat([df, one_hot_encoded], axis=1)
							df = df.drop([column_name], axis=1)
					# else: #Have to make sure the classes in the test set match those from the original training set

						else:
							return flask.jsonify({'success': False, 'message': f'Column {column_name} has too many categories to be one-hot encoded. Drop this column or encode as integer instead.'})
					else:
						response = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(filename[:-8] + '_dataset'))
						file_binary_content = response['Body'].read()
						detected_encoding = detect(file_binary_content)['encoding']  # Flexible to different encoding schemas
						file_content = file_binary_content.decode(detected_encoding)
						data = StringIO(file_content)
						train_df = pd.read_csv(data)
						df_mappings = train_df[[column_name, column_name + '_mapping']].drop_duplicates()
						mappings = df_mappings.set_index(column_name + '_mapping')[column_name].to_dict()
						df = createMappingColumn(df, column_name, mappings)
			except Exception as e:
				if 'Unable to allocate' in str(e):
					message = f'Column {column_name} has too many categories to be one-hot encoded. Drop this column or encode as integer instead.'
				else:
					message = 'Cannot convert column '+column_name+' to type '+row['data_type']
				return flask.jsonify({'success': False, 'message': message})
	csv_buffer = StringIO()
	df.to_csv(csv_buffer, index=False)
	try:
		response = S3_CONNECTION['client'].put_object(Body=csv_buffer.getvalue(), Bucket=bucket_name, Key=quote(filename))
	except:
		return flask.jsonify({'success': False, 'message': 'Failed to save testset to storage'})
	if len(new_missing_columns) > 0:
		return flask.jsonify({'success': True, 'name': filename, 'message': 'File uploaded. Rows dropped with missing values in '+', '.join(new_missing_columns)})
	else:
		return flask.jsonify({'success': True, 'name':filename, 'message':'File uploaded. Retesting...'})

# @app.route("/verify_dataset", methods=['POST'])
# def verify_dataset():
# 	file = flask.request.files['file']
# 	file_binary_content = file.read()
# 	detected_encoding = detect(file_binary_content)['encoding'] #Flexible to different encoding schemas
# 	file_content = file_binary_content.decode(detected_encoding)
# 	data = StringIO(file_content)
# 	df = pd.read_csv(data)
# 	if 'class' in df.columns:
# 		if df['class'].isnull().any():
# 			return flask.jsonify({'success': False, 'message': "Class column cannot contain missing values."})
# 		else:
# 			if df['class'].dtype == 'float64' or df['class'].dtype == 'object':
# 				return flask.jsonify({'success': False, 'message': "Class column must have boolean or integer type."})
# 			else:
# 				return flask.jsonify({'success': True, 'message': "All good."})
# 	else:
# 		return flask.jsonify({'success': False, 'message': "Dataset must have column with label 'class'."})

def get_column_types_internal(df):
	columns_with_dash = df.columns[(df == '-').any()].tolist()
	if len(columns_with_dash) > 0:  # If we have columns where dashes are used as missing values, determine if numeric
		df.replace('-', np.nan, inplace=True)
		for col in columns_with_dash:
			try:
				df[col] = pd.to_numeric(df[col])  # Try converting non-missing values to numeric
			except ValueError:
				pass  # If there's an error, it's not numeric
	data_types = df.dtypes.apply(str).to_dict()
	missing_values = {}
	for column_name, data_type in data_types.items():
		if data_type == 'float64':
			data_types[column_name] = 'float'
			if df[column_name].isnull().any():
				if (df[column_name].dropna() % 1 == 0).all():  # If can be converted to integer without missing values
					if df[column_name].dropna().isin([0, 1]).all():  # If boolean
						data_types[column_name] = 'bool'
					else:
						data_types[column_name] = 'integer'
		elif data_type == 'int64':
			if df[column_name].isin([0, 1]).all():  # Check if boolean
				data_types[column_name] = 'bool'
			else:
				data_types[column_name] = 'integer'
		elif data_type == 'object':
			if df[column_name].isnull().any():  # If missing values, may be bool instead
				temp_column = df[column_name].dropna().astype(str)
				if temp_column.str.lower().isin(['yes', 'no']).all():
					df[column_name] = df[column_name].astype(str).str.lower().map({'yes': 1, 'no': 0})
					data_types[column_name] = 'bool'
				elif temp_column.str.lower().isin(['true', 'false']).all():
					df[column_name] = df[column_name].astype(str).str.lower().map({'true': 1, 'false': 0})
					data_types[column_name] = 'bool'
				else:
					data_types[column_name] = 'string'
			else:
				if df[column_name].astype(str).str.lower().isin(
						['yes', 'no']).all():  # If only yes and no, convert to boolean
					df[column_name] = df[column_name].astype(str).str.lower().map({'yes': 1, 'no': 0})
					data_types[column_name] = 'bool'
				elif df[column_name].astype(str).str.lower().isin(['true', 'false']).all():
					df[column_name] = df[column_name].astype(str).str.lower().map({'true': 1, 'false': 0})
					data_types[column_name] = 'bool'
				else:
					data_types[column_name] = 'string'
		if df[column_name].isnull().any():
			missing_values[column_name] = True
		else:
			missing_values[column_name] = False
	return data_types, missing_values


@app.route("/get_column_types", methods=["POST"])
@apiKey_required
def get_column_types():
	file = flask.request.files['file']
	filename= file.filename
	file_binary_content = file.read()
	detected_encoding = detect(file_binary_content)['encoding']  # Flexible to different encoding schemas
	file_content = file_binary_content.decode(detected_encoding)
	data = StringIO(file_content)
	df = pd.read_csv(data)

	data_types, missing_values = get_column_types_internal(df)
	user_uuid = flask.request.form['user_uuid']
	outfilename = filename[:-4] + '_' + user_uuid
	outfilename_o = filename[:-4] +  '_o' + '_' + user_uuid
	bucket_name = 'classify'
	csv_buffer = StringIO()
	df.to_csv(csv_buffer, index=False)
	try:
		response = S3_CONNECTION['client'].put_object(Body=csv_buffer.getvalue(), Bucket=bucket_name, Key=quote(outfilename + '_dataset'))
		# S3_CONNECTION['client'].put_object(Body=csv_buffer.getvalue(), Bucket=bucket_name,
		# 								   Key=quote(outfilename_o + '_dataset'))
		S3_CONNECTION['client'].copy_object(Bucket='classify', Key=quote(outfilename_o + '_dataset'), CopySource={'Bucket': 'classify', 'Key': outfilename + '_dataset'})
	except Exception as e:
		return flask.jsonify({'success': False, 'message': str(e)})
	return flask.jsonify({'success': True, 'data_types':data_types, 'missing_values':missing_values})

@app.route("/change_column_types", methods=["POST"])
@apiKey_required
def change_column_types():
	success = True
	message = 'Uploaded to storage'
	filename = flask.request.json['filename']
	outfilename = filename[:-4]
	data_types = flask.request.json['data_types']
	report_uuid = flask.request.json['report_uuid']
	try:
		response = S3_CONNECTION['client'].get_object(Bucket='classify', Key=quote(outfilename+'_dataset'))
		file_binary_content = response['Body'].read()
		detected_encoding = detect(file_binary_content)['encoding']  # Flexible to different encoding schemas
		file_content = file_binary_content.decode(detected_encoding)
		data = StringIO(file_content)
		df = pd.read_csv(data)
	except:
		return flask.jsonify({'success': False, 'message': 'Failed to get dataset from storage'})
	df.index.name = 'index'
	data_types = sorted(json.loads(data_types), key=lambda x: x['data_type'] != 'categorical') #Handle categorical variables first (so that imputing works)
	for row in data_types:
		column_name = row['column']
		if column_name == df.index.name: #Skip the index column
			df = df.set_index(column_name)
			continue
		if column_name not in df.columns: #Probably can only happen for pre-classify-2 files
			if row['checked']:
				return flask.jsonify({'success': False, 'message': f'Column {column_name} cannot be included because it was not in original dataset uploaded before Classify v2. Newly uploaded files will allow this.'})
			else:
				continue
		if not row['checked']:
			df = df.drop([column_name], axis=1)
		else:
			if row['missing'] == 'constant':
				fill_value = row['fill_value']
				try:
					df[column_name] = df[column_name].fillna(fill_value)
				except:
					return flask.jsonify({'success': False, 'message': 'Cannot fill column '+column_name+' with value '+str(fill_value)})
			elif row['missing'] == 'drop':
				df = df.dropna(subset=[column_name])
			elif row['missing'] == 'synthetic':
				if row['data_type'] == 'categorical': #Can't impute categorical, so just use most common category
					df[column_name] = df[column_name].fillna(df[column_name].mode()[0])
				else:
					columns = df.columns
					missing_indices = df.isna().stack()[df.isna().stack()].index.tolist()
					new = IterativeImputer().fit_transform(df)  # Fill missing values with imputed synthetic data
					if len(columns) != len(new[0]):
						return flask.jsonify({'success': False, 'message': 'Cannot synthetically fill columns with no real values.'})
					df = pd.DataFrame(new, columns=columns)
					for df_row, col in missing_indices:
						if col != column_name:
							df.at[df_row, col] = np.nan
			try:
				if row['data_type'] == 'float' or row['data_type'] == 'bool':
					df[column_name] = df[column_name].astype(row['data_type'])
				elif row['data_type'] == 'integer':
					df[column_name] = df[column_name].round().astype(int)
				else: #Must be categorical
					if not 'class' in row: #If class column is categorical, leave as is for now instead of one-hot encoding
						column_ratio = len(df[column_name].unique()) / len(df[column_name])
						if column_ratio <= 0.05: #Somewhat arbitrary threshold that can be tweaked
							one_hot_encoded = pd.get_dummies(df[column_name])
							encoding_columns = one_hot_encoded.columns.tolist()
							row['categories'] = encoding_columns
							one_hot_encoded = one_hot_encoded.add_prefix(column_name+'_')
							df = pd.concat([df, one_hot_encoded], axis=1)
							df = df.drop([column_name], axis=1)
						else:
							return flask.jsonify({'success': False, 'message': f'Column {column_name} has too many categories to be one-hot encoded. Drop this column or encode as integer instead.'})
					else:
						row['categories'] = df[column_name+'_mapping'].unique().tolist()
			except Exception as e:
				if 'Unable to allocate' in str(e):
					message = f'Column {column_name} has too many categories to be one-hot encoded. Drop this column or encode as integer instead.'
				else:
					message = 'Cannot convert column '+column_name+' to type '+row['data_type']
				return flask.jsonify({'success': False, 'message': message})
			if 'class' in row:
				num_classes = len(df[column_name].unique())
				if num_classes < 2:
					return flask.jsonify({'success': False, 'message': 'The class column must have more than one class.'})
			if column_name.lower() == 'index':
				try:
					df.set_index(column_name, inplace=True)
					df.index.name = 'index'
				except:
					df = df.drop(['index'], axis=1)
	if len(df) == 0:
		return flask.jsonify({'success': False, 'message': 'All rows dropped due to missing values. Choose alternate fill method.'})
	csv_buffer = StringIO()
	df.to_csv(csv_buffer)
	try:
		response = S3_CONNECTION['client'].put_object(Body=csv_buffer.getvalue(), Bucket='classify', Key=quote(outfilename+'_dataset'))
	except:
		return flask.jsonify({'success': False, 'message': 'Failed to save dataset to storage'})
	update_data = {
		'report_uuid': report_uuid,
		'status': 'Uploaded',
		'report_file': 'results/' + outfilename + '_report.csv',
		'results_file': 'results/' + outfilename + '_results.json',
		'auth': auth}
	status = requests.post("http://" + server_ip + ":" + server_port + server_root_url+"/reports/update-processing", data=update_data, headers={'Authorization': f'Bearer {EXPECTED_API_KEY}', 'Accept': 'application/json'})
	return flask.jsonify({'success': success, 'message': message, 'data_types':data_types})


@app.route("/get-ml-options", methods=["GET"])
@apiKey_required
def get_options():
	allModels = ['randomforest', 'neuralnetwork', 'tabpfn', 'xgboost', 'gradientboosting', 'histgradientboosting', 'bagging', 'sgdclassifier', 'logisticregression', 'kneighbors', 'spectralclustering', 'kmeans']

	options = {
		# "multiclass": {
		# 	"type": "bool",
		# 	"default": False,
		# 	"models": allModels,
		# 	"help": "Multiclassification dataset"
		# },
		"separate_testset": {
			"type": "bool",
			"default": False,
			"models": allModels,
			"help": "Upload testset as a separate file"
		},
		"shap_feature_explainability": {
			"type": "bool",
			"default": True,
			"models": allModels,
			"help": "Calculate SHAP (feature explainability/importance) scores"
		},
		"synthesize_original": {
			"type": "bool",
			"default": False,
			"models": allModels,
			"help": "Add synthetic examples to original dataset"
		},
		"parameter_tune": {
			"type": "bool",
			"default": True,
			"models": allModels,
			"help": "Perform hyperparameter tuning"
		},
		"synthesize_new": {
			"type": "bool",
			"default": False,
			"models": allModels,
			"help": "Generate entirely new synthetic dataset"
		},
		"visualize": {
			"type": "bool",
			"default": True,
			"models": allModels,
			"help": "display visualizations"
		},
		"standard_scaler": {
			"type": "bool",
			"default": False,
			"models": allModels,
			"help": "Check to use standard scaler. Leave false to use Min Max Scaler. Standard scaler is recommended for normally distributed data and clustering models."
		},
		"train_group": {
			"type": "list",
			"default": allModels,
			"models": allModels,
			"help": "list of implemented models"
		},
		"test_size": {
			"type": "float",
			"default": 0.2,
			"models": allModels,
			"help": "size of the testing split"
		},
		"n_iter": {
			"type": "int",
			"default": 100,
			"models": allModels + ['parameter'],
			"help": "Number of parameter settings that are sampled (if parameter_tune is checked)"
		},
		"train_sample_type": {
			"type": "int",
			"default": 0,
			"models": allModels,
			"help": "0=no sampling, 1=undersample, 2=oversample"
		},
		"shap_diagram_features": {
			"type": "int",
			"default": 10,
			"models": allModels,
			"help": "number of features to show in SHAP diagram"
		},
		"random_state": {
			"type": "int",
			"default": 42,
			"models": allModels,
			"help": "Pass an int for reproducible output across multiple function calls"
		},
		"shap_sample_size": {
			"type": "int",
			"default": 10,
			"models": ['tabpfn'],
			"help": "number of rows to sample for SHAP calculation (if SHAP is selected) (affects TabPFN model only, all other models will use all rows)"
		},
		"folds": {
			"type": "int",
			"default": 5,
			"models": allModels,
			"help": "Number of cross validation folds in final prediction"
		},
		"repeats": {
			"type": "int",
			"default": 1,
			"models": allModels,
			"help": "Number of times to shuffle cross validation"
		},
		"synthesize_model": {
			"type": "str",
			"default": "tabular",
			"models": allModels,
			"help": "model used to synthesize data (options are tabular, ctgan, copulagan, and tvae)"
		},
		"parameter_goal": {
			"type": "list",
			"default": ["f1_macro","precision_macro","accuracy","recall_macro"],
			"models": allModels + ['parameter'],
			"help": "Metric to optimize in parameter tuning"
		},
		"n_estimators_start": {
			"type": "int",
			"default": 10,
			"models": ['randomforest', 'gradientboosting', 'xgboost', 'bagging', 'parameter'],
			"help": "starting number for estimators (random forest, gradient boosting, xgboost, bagging)"
		},
		"c_start": {
			"type": "float",
			"default": 0.1,
			"models": ['logisticregression', 'parameter'],
			"help": "Starting number for C (logistic regression)"
		},
		"n_estimators_stop": {
			"type": "int",
			"default": 200,
			"models": ['randomforest', 'gradientboosting', 'xgboost', 'bagging', 'parameter'],
			"help": "stopping number for estimators (random forest, gradient boosting, xgboost, bagging)"
		},
		"c_stop": {
			"type": "float",
			"default": 100,
			"models": ['logisticregression', 'parameter'],
			"help": "Stopping number for C (logistic regression)"
		},
		"n_estimators_step": {
			"type": "int",
			"default": 10,
			"models": ['randomforest', 'gradientboosting', 'xgboost', 'bagging', 'parameter'],
			"help": "step size for number of estimators (random forest, gradient boosting, xgboost, bagging)"
		},
		"c_step": {
			"type": "float",
			"default": 0.1,
			"models": ['logisticregression', 'parameter'],
			"help": "Step size for C (logistic regression)"
		},
		"max_depth_start": {
			"type": "int",
			"default": 5,
			"models": ['randomforest', 'histgradientboosting', 'xgboost', 'parameter'],
			"help": "starting number for depth (random forest, hist gradient boosting, xgboost)"
		},
		"max_features_start": {
			"type": "float",
			"default": 0.02,
			"models": ['gradientboosting', 'bagging', 'parameter'],
			"help": "starting proportion of features to use at each split (gradient boosting, bagging)"
		},
		"max_depth_stop": {
			"type": "int",
			"default": 500,
			"models": ['randomforest', 'histgradientboosting', 'xgboost', 'parameter'],
			"help": "stopping number for depth (random forest, hist gradient boosting, xgboost)"
		},
		"max_features_stop": {
			"type": "float",
			"default": 1.0,
			"models": ['gradientboosting', 'bagging', 'parameter'],
			"help": "stopping proportion of features to use at each split (gradient boosting, bagging)"
		},
		"max_depth_step": {
			"type": "int",
			"default": 10,
			"models": ['randomforest', 'histgradientboosting', 'xgboost', 'parameter'],
			"help": "step size for max depth (random forest, hist gradient boosting, xgboost)"
		},
		"max_features_step": {
			"type": "float",
			"default": 0.02,
			"models": ['gradientboosting', 'bagging', 'parameter'],
			"help": "step size for proportion of features to use at each split (gradient boosting, bagging)"
		},
		"subsample_start": {
			"type": "float",
			"default": 0.1,
			"models": ['gradientboosting', 'bagging', 'xgboost', 'parameter'],
			"help": "starting number for subsample size (gradient boosting, bagging)"
		},
		"validation_fraction_start": {
			"type": "float",
			"default": 0.01,
			"models": ['gradientboosting', 'histgradientboosting', 'sgdclassifier', 'parameter'],
			"help": "starting number for validation fraction (gradient boosting, hist gradient boosting, sgd classifier)"
		},
		"subsample_stop": {
			"type": "float",
			"default": 1,
			"models": ['gradientboosting', 'bagging', 'xgboost', 'parameter'],
			"help": "stopping number for subsample size (gradient boosting, bagging)"
		},
		"validation_fraction_stop": {
			"type": "float",
			"default": 0.5,
			"models": ['gradientboosting', 'histgradientboosting', 'sgdclassifier', 'parameter'],
			"help": "stopping number for validation fraction (gradient boosting, hist gradient boosting, sgd classifier)"
		},
		"subsample_step": {
			"type": "float",
			"default": 0.1,
			"models": ['gradientboosting', 'bagging', 'xgboost', 'parameter'],
			"help": "step size for subsample size (gradient boosting, bagging)"
		},
		"validation_fraction_step": {
			"type": "float",
			"default": 0.01,
			"models": ['gradientboosting', 'histgradientboosting', 'sgdclassifier', 'parameter'],
			"help": "step size for validation fraction (gradient boosting, hist gradient boosting, sgd classifier)"
		},
		"n_iter_no_change_start": {
			"type": "int",
			"default": 5,
			"models": ['gradientboosting', 'histgradientboosting', 'sgdclassifier', 'parameter'],
			"help": "starting number for iteration stopping point (gradient boosting, hist gradient boosting, sgd classifier)"
		},
		"learning_rate_start": {
			"type": "float",
			"default": 0.01,
			"models": ['histgradientboosting', 'parameter'],
			"help": "starting number for learning rate (histogram gradient boosting)"
		},
		"n_iter_no_change_stop": {
			"type": "int",
			"default": 50,
			"models": ['gradientboosting', 'histgradientboosting', 'sgdclassifier', 'parameter'],
			"help": "stopping number for iteration stopping point (gradient boosting, hist gradient boosting, sgd classifier)"
		},
		"learning_rate_stop": {
			"type": "float",
			"default": 1,
			"models": ['histgradientboosting', 'parameter'],
			"help": "stopping number for learning rate (histogram gradient boosting)"
		},
		"n_iter_no_change_step": {
			"type": "int",
			"default": 5,
			"models": ['gradientboosting', 'histgradientboosting', 'sgdclassifier', 'parameter'],
			"help": "step size for iteration stopping point (gradient boosting, hist gradient boosting, sgd classifier)"
		},
		"learning_rate_step": {
			"type": "float",
			"default": 0.01,
			"models": ['histgradientboosting', 'parameter'],
			"help": "step size for learning rate (histogram gradient boosting)"
		},
		"nn_hidden_layer_sizes_start": {
			"type": "int",
			"default": 10,
			"models": ['neuralnetwork', 'parameter'],
			"help": "Starting number for hidden layer size (neural network model)"
		},
		"nn_hidden_layer_depth_start": {
			"type": "int",
			"default": 1,
			"models": ['neuralnetwork', 'parameter'],
			"help": "Starting number for number of hidden layers (neural network model)"
		},
		"nn_hidden_layer_sizes_stop": {
			"type": "int",
			"default": 1000,
			"models": ['neuralnetwork', 'parameter'],
			"help": "Stopping number for hidden layer size (neural network model)"
		},
		"nn_hidden_layer_depth_stop": {
			"type": "int",
			"default": 2,
			"models": ['neuralnetwork', 'parameter'],
			"help": "Stopping number for number of hidden layers (neural network model)"
		},
		"nn_hidden_layer_sizes_step": {
			"type": "int",
			"default": 10,
			"models": ['neuralnetwork', 'parameter'],
			"help": "Step size for hidden layer size (neural network model)"
		},
		"nn_hidden_layer_depth_step": {
			"type": "int",
			"default": 1,
			"models": ['neuralnetwork', 'parameter'],
			"help": "step size for number of hidden layers (neural network model)"
		},
		"nn_learning_rate_start": {
			"type": "float",
			"default": 0.0001,
			"models": ['neuralnetwork', 'parameter'],
			"help": "Starting number for learning rate (neural network model)"
		},
		"alpha_start": {
			"type": "float",
			"default": 0.000001,
			"models": ['neuralnetwork', 'sgdclassifier', 'parameter'],
			"help": "starting number for alpha (neural network model, sgd classifier)"
		},
		"nn_learning_rate_stop": {
			"type": "float",
			"default": 0.01,
			"models": ['neuralnetwork', 'parameter'],
			"help": "Stopping number for learning rate (neural network model)"
		},
		"alpha_stop": {
			"type": "float",
			"default": 0.001,
			"models": ['neuralnetwork', 'sgdclassifier', 'parameter'],
			"help": "stopping number for alpha (neural network model, sgd classifier)"
		},
		"nn_learning_rate_step": {
			"type": "float",
			"default": 0.001,
			"models": ['neuralnetwork', 'parameter'],
			"help": "Step size for learning rate (neural network model)"
		},
		"alpha_step": {
			"type": "float",
			"default": 0.00001,
			"models": ['neuralnetwork', 'sgdclassifier', 'parameter'],
			"help": "step size for alpha (neural network model, sgd classifier)"
		},

		"nearest_neighbors_start": {
			"type": "int",
			"default": 5,
			"models": ['spectralclustering'],
			"help": "Starting value for number of neighbors for the nearest-neighbors graph when affinity method is nearest_neighbors"
		},
		"num_components_start": {
			"type": "int",
			"default": 2,
			"models": ['spectralclustering'],
			"help": "Starting number of eigenvectors to use for the spectral embedding. A good default value is the expected number of classes in your dataset."
		},
		"nearest_neighbors_stop": {
			"type": "int",
			"default": 50,
			"models": ['spectralclustering'],
			"help": "Stopping value for number of neighbors for the nearest-neighbors graph when affinity method is nearest_neighbors"
		},
		"num_components_stop": {
			"type": "int",
			"default": 15,
			"models": ['spectralclustering'],
			"help": "Max number of eigenvectors to use for the spectral embedding."
		},
		"nearest_neighbors_step": {
			"type": "int",
			"default": 5,
			"models": ['spectralclustering'],
			"help": "Step value for number of neighbors for the nearest-neighbors graph when affinity method is nearest_neighbors"
		},
		"num_components_step": {
			"type": "int",
			"default": 2,
			"models": ['spectralclustering'],
			"help": "Step value for num_components"
		},

		"max_iter_start": {
			"type": "int",
			"default": 100,
			"models": ['kmeans'],
			"help": "Start value for max iterations, the maximum number of iterations for updating the clusters"
		},
		"max_iter_stop": {
			"type": "int",
			"default": 500,
			"models": ['kmeans'],
			"help": "Stop value for max iterations, the maximum number of iterations for updating the clusters"
		},
		"max_iter_step": {
			"type": "int",
			"default": 50,
			"models": ['kmeans'],
			"help": "Step value for max iterations, the maximum number of iterations for updating the clusters"
		},


		"n_init_start": {
			"type": "int",
			"default": 5,
			"models": ['kmeans'],
			"help": "Start value for number of initializations, Number of times the k-means algorithm is run with different centroid seeds"
		},
		"n_init_step": {
			"type": "int",
			"default": 5,
			"models": ['kmeans'],
			"help": "Step value for number of initializations, Number of times the k-means algorithm is run with different centroid seeds"
		},
		"n_init_stop": {
			"type": "int",
			"default": 20,
			"models": ['kmeans'],
			"help": "Stop value for number of initializations, Number of times the k-means algorithm is run with different centroid seeds"
		},
		"n_init_step": {
			"type": "int",
			"default": 5,
			"models": ['kmeans'],
			"help": "Step value for number of initializations, Number of times the k-means algorithm is run with different centroid seeds"
		},
		"affinity_method": {
			 "type": "list",
            "default": ['rbf','nearest_neighbors'],
			"models": ['spectralclustering'],
			"help": "model used to compute the affinity (similarity) matrix (options are rbf and nearest_neighbors). Incompatible with multiclass"
		}


	}
	return flask.jsonify(options)

@app.route("/get-ml-options-uns", methods=["GET"])
@apiKey_required
def get_options_uns():
	unsModels = ['spectralclustering', 'kmeans', 'hdbscan']

	options = {
		# "multiclass": {
		# 	"type": "bool",
		# 	"default": False,
		# 	"models": allModels,
		# 	"help": "Multiclassification dataset"
		# },
		"num_clusters": {
			"type": "int",
			"default": 2,
			"models": ['spectralclustering','kmeans'],
			"help": "Number of clusters, used as start value if parameter tuning"
		},
		"num_clusters_step": {
			"type": "int",
			"default": 1,
			"models": ['spectralclustering', 'kmeans'],
			"help": "Step value for number of clusters when parameter tuning"
		},
		"num_clusters_stop": {
			"type": "int",
			"default": 5,
			"models": ['spectralclustering', 'kmeans'],
			"help": "Highest value for number of clusters when parameter tuning"
		},


		"parameter_tune": {
			"type": "bool",
			"default": True,
			"models": unsModels,
			"help": "Perform hyperparameter tuning"
		},
		"visualize": {
			"type": "bool",
			"default": True,
			"models": unsModels,
			"help": "display visualizations"
		},
		"standard_scaler": {
			"type": "bool",
			"default": False,
			"models": unsModels,
			"help": "Check to use standard scaler. Leave false to use Min Max Scaler. Standard scaler is recommended for normally distributed data and clustering models."
		},
		"train_group": {
			"type": "list",
			"default": unsModels,
			"models": unsModels,
			"help": "list of implemented models"
		},
		"n_iter": {
			"type": "int",
			"default": 100,
			"models": unsModels + ['parameter'],
			"help": "Number of parameter settings that are sampled (if parameter_tune is checked)"
		},

		"random_state": {
			"type": "int",
			"default": 42,
			"models": unsModels,
			"help": "Pass an int for reproducible output across multiple function calls"
		},

		"parameter_goal": {
			"type": "list",
			"default": ["silhouette_score", "calinski_harabasz_score", "davies_bouldin_score"],
			"models": unsModels + ['parameter'],
			"help": "Metric to optimize in parameter tuning"
		},

		"nearest_neighbors_start": {
			"type": "int",
			"default": 5,
			"models": ['spectralclustering'],
			"help": "Starting value for number of neighbors for the nearest-neighbors graph when affinity method is nearest_neighbors"
		},
		"num_components_start": {
			"type": "int",
			"default": 2,
			"models": ['spectralclustering'],
			"help": "Starting number of eigenvectors to use for the spectral embedding. A good default value is the expected number of classes in your dataset."
		},
		"nearest_neighbors_stop": {
			"type": "int",
			"default": 50,
			"models": ['spectralclustering'],
			"help": "Stopping value for number of neighbors for the nearest-neighbors graph when affinity method is nearest_neighbors"
		},
		"num_components_stop": {
			"type": "int",
			"default": 15,
			"models": ['spectralclustering'],
			"help": "Max number of eigenvectors to use for the spectral embedding."
		},
		"nearest_neighbors_step": {
			"type": "int",
			"default": 5,
			"models": ['spectralclustering'],
			"help": "Step value for number of neighbors for the nearest-neighbors graph when affinity method is nearest_neighbors"
		},
		"num_components_step": {
			"type": "int",
			"default": 2,
			"models": ['spectralclustering'],
			"help": "Step value for num_components"
		},

		"max_iter_start": {
			"type": "int",
			"default": 100,
			"models": ['kmeans'],
			"help": "Start value for max iterations, the maximum number of iterations for updating the clusters"
		},
		"max_iter_stop": {
			"type": "int",
			"default": 500,
			"models": ['kmeans'],
			"help": "Stop value for max iterations, the maximum number of iterations for updating the clusters"
		},
		"max_iter_step": {
			"type": "int",
			"default": 50,
			"models": ['kmeans'],
			"help": "Step value for max iterations, the maximum number of iterations for updating the clusters"
		},


		"n_init_start": {
			"type": "int",
			"default": 5,
			"models": ['kmeans'],
			"help": "Start value for number of initializations, Number of times the k-means algorithm is run with different centroid seeds"
		},
		"n_init_step": {
			"type": "int",
			"default": 5,
			"models": ['kmeans'],
			"help": "Step value for number of initializations, Number of times the k-means algorithm is run with different centroid seeds"
		},
		"n_init_stop": {
			"type": "int",
			"default": 20,
			"models": ['kmeans'],
			"help": "Stop value for number of initializations, Number of times the k-means algorithm is run with different centroid seeds"
		},
		"n_init_step": {
			"type": "int",
			"default": 5,
			"models": ['kmeans'],
			"help": "Step value for number of initializations, Number of times the k-means algorithm is run with different centroid seeds"
		},
		"affinity_method": {
			 "type": "list",
            "default": ['rbf','nearest_neighbors'],
			"models": ['spectralclustering'],
			"help": "model used to compute the affinity (similarity) matrix (options are rbf and nearest_neighbors). Incompatible with multiclass"
		},
		"min_cluster_size_start": {
			"type": "int",
			"default": 5,
			"models": ['hdbscan'],
			"help": "Minimum number of points required for a cluster, used as start value in parameter tuning"
		},
		"min_cluster_size_step": {
			"type": "int",
			"default": 5,
			"models": ['hdbscan', 'parameter'],
			"help": "Step value for minimum number of points in a cluster"
		},
		"min_cluster_size_stop": {
			"type": "int",
			"default": 100,
			"models": ['hdbscan', 'parameter'],
			"help": "Stop value minimum number of points in a cluster"
		},
		"min_samples_start": {
			"type": "int",
			"default": 5,
			"models": ['hdbscan'],
			"help": "A higher min_samples value means more points are classified as noise, used as start value in parameter tuning"
		},
		"min_samples_step": {
			"type": "int",
			"default": 2,
			"models": ['hdbscan', 'parameter'],
			"help": "Step for min_samples, a higher min_samples value means more points are classified as noise"
		},
		"min_samples_stop": {
			"type": "int",
			"default": 200,
			"models": ['hdbscan', 'parameter'],
			"help": "Stop value for min_samples, decided as the minimum of (the higher of either 10 or the dataset length) and (this parameter)"
		},
		"cluster_selection_epsilon_start": {
			"type": "float",
			"default": 0.0,
			"models": ["hdbscan", 'parameter'],
			"help": "Start value for cluster_selection_epsilon, which controls how far apart clusters can be before being merged."
		},
		"cluster_selection_epsilon_step": {
			"type": "float",
			"default": 0.1,
			"models": ["hdbscan", 'parameter'],
			"help": "Step value for cluster_selection_epsilon."
		},
		"cluster_selection_epsilon_stop": {
			"type": "float",
			"default": 1.0,
			"models": ["hdbscan", 'parameter'],
			"help": "Stop value for cluster_selection_epsilon."
		},


	}

	return flask.jsonify(options)


if __name__ == "__main__":
	app.run(host="0.0.0.0", port=int(api_port), debug=False)
