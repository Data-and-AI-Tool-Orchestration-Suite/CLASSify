import json
import math
import os
import shutil
from os import listdir
from os.path import isfile, join
import tarfile
from io import StringIO

from sdv.sampling import Condition
from sdmetrics.reports.single_table import QualityReport
from sdv.single_table import CTGANSynthesizer
from sdv.single_table import CopulaGANSynthesizer
from sdv.single_table import TVAESynthesizer
from sdv.lite import SingleTablePreset
from sdv.metadata import SingleTableMetadata
import pandas as pd
import numpy as np
from urllib.parse import quote

def make_tarfile(output_filename, source_dir):
    with tarfile.open(output_filename, "w:gz") as tar:
        tar.add(source_dir, arcname=os.path.basename(source_dir))

def get_report(real_data, metadata_obj, model, num_rows=None, conditions=None):

    #make size the same as input data
    if num_rows is None:
        num_rows = real_data.shape[0]

    if conditions is not None:
        synthetic_data = model.sample_from_conditions(conditions=conditions, max_tries_per_batch=1000)

    else:
        synthetic_data = model.sample(num_rows=num_rows)

    #this is needed with constrains
    synthetic_data = synthetic_data.sample(frac=1).reset_index(drop=True)

    metadata_dict = metadata_obj.to_dict()

    report = QualityReport()
    report.generate(real_data, synthetic_data, metadata_dict)


    details = report.get_details(property_name='Column Shapes')

    dataset_metrics = dict()
    dataset_metrics['overall_score'] = report.get_score()
    dataset_metrics['size'] = int(num_rows)
    dataset_metrics['columns'] = []
    for index, row in details.iterrows():
        column_metrics = dict()
        column_metrics['name'] = row[0]
        column_metrics['metric'] = row[1]
        column_metrics['quality_score'] = row[2]
        dataset_metrics['columns'].append(column_metrics)


    # print(dataset_metrics)
    return dataset_metrics, synthetic_data

def train_model(model_name, real_data, metadata_obj):

    model = None

    if model_name == 'tabular':
        model = SingleTablePreset(metadata_obj, name='FAST_ML')


    elif model_name == 'ctgan':
        model = CTGANSynthesizer(metadata_obj)


    elif model_name == 'copulagan':
        model = CopulaGANSynthesizer(metadata_obj)


    elif model_name == 'tvae':
        model = TVAESynthesizer(metadata_obj)

    else: #Do tabular by default
        model = SingleTablePreset(metadata_obj, name='FAST_ML')

    model.fit(real_data)

    return model

def get_conditions(size):

    # create ballanced set
    num_rows_false = math.floor(size/2)
    num_rows_true = num_rows_false

    if (num_rows_false + num_rows_true) < size:
        num_rows_true += 1

    true_condition = Condition({'class': True}, num_rows=num_rows_false)
    false_condition = Condition({'class': False}, num_rows=num_rows_true)
    conditions = [true_condition, false_condition]

    return conditions

def get_conditionsMulticlass(size, classes):

    # create ballanced set
    size_class = int(size / len(classes)) #How many rows to make of each class
    conditions = []
    for mclass in classes:
        condition = Condition({'class': mclass}, num_rows=size_class)
        conditions.append(condition)

    return conditions

def get_ballance(real_data):

    is_ballanced = False
    false_count = len(real_data) - real_data['class'].sum()
    true_count = len(real_data) - false_count

    if false_count == true_count:
        is_ballanced = True

    make_type = True
    make_count = false_count - true_count

    if true_count > false_count:
        make_type = False
        make_count = true_count - false_count

    conditions = [Condition({'class': make_type}, num_rows=int(make_count))]

    return conditions, make_count, is_ballanced

def get_ballanceMulticlass(real_data):

    is_ballanced = False
    classes = real_data['class'].unique().tolist() #Get all classes
    counts = {}
    for mclass in classes:
        value_count = real_data['class'].value_counts()[mclass] #How many of that class in dataset
        counts[mclass] = value_count

    is_equal = len(set(counts.values())) == 1
    if is_equal:
        is_ballanced = True

    max_class = max(counts, key=counts.get)
    lower_counts = counts.copy()
    del lower_counts[max_class] #Get all classes except the one with the most entries

    conditions = []
    make_count = 0 #Will get total number of rows we need to add
    for mclass in lower_counts.keys():
        diff = counts[max_class] - lower_counts[mclass] #Difference between max class and this class
        make_count = make_count + diff
        condition = Condition({'class': mclass}, num_rows=diff) #Create that many rows of this class
        conditions.append(condition)

    return conditions, make_count, is_ballanced


def build_dataset(args, real_data, S3_CONNECTION, filename_key):
    dataset_path = args.dataset_path
    slash = dataset_path.rfind('/')
    dataset_name = dataset_path[slash+1:]
    metadata_obj = process_metadata(real_data, S3_CONNECTION, filename_key)
    size_list = []
    size_list.append(real_data.shape[0])

    all_metrics = dict()
    return_df = pd.DataFrame()
    model_name = args.synthesize_model
    model = train_model(model_name, real_data, metadata_obj)
    # ballance the set
    if args.multiclass:
        conditions, make_size, is_ballanced = get_ballanceMulticlass(real_data)
    else:
        conditions, make_size, is_ballanced = get_ballance(real_data)
    if not is_ballanced and args.synthesize_original:
        # This line creates a report where it improves the original set by balancing the class labels
        dataset_metrics, synthetic_data = get_report(real_data, metadata_obj, model, num_rows=make_size, conditions=conditions)
        real_data_ballanced = pd.concat([real_data, synthetic_data], axis=0)
        real_data_ballanced = real_data_ballanced.sample(frac=1).reset_index(drop=True)
        real_dataset_buffer = StringIO()
        real_data_ballanced.to_csv(real_dataset_buffer, index=False)
        response = S3_CONNECTION['client'].put_object(Body=real_dataset_buffer.getvalue(), Bucket='classify',
                                                      Key=quote(filename_key + '_synthetic_balanced'))

        return_df = real_data_ballanced
        if model_name not in all_metrics:
            all_metrics[model_name] = [dataset_metrics]
        else:
            all_metrics[model_name].append(dataset_metrics)

    elif is_ballanced and args.synthesize_original:
        return_df = real_data
    if args.synthesize_new:
        for size in size_list:
            # create ballanced set
            if args.multiclass:
                classes = real_data['class'].unique().tolist()
                conditions = get_conditionsMulticlass(size, classes)
            else:
                conditions = get_conditions(size)
            #generate and save dataset
            # This line is printing out a report for an entirely new synthetic set
            dataset_metrics, synthetic_data = get_report(real_data, metadata_obj, model, num_rows=size,
                                                         conditions=conditions)
            synthetic_data_path = os.path.join(args.synthesize_output_path, dataset_name[:-4] + '_synthetic_new.csv')
            synthetic_dataset_buffer = StringIO()
            synthetic_data.to_csv(synthetic_dataset_buffer, index=False)
            response = S3_CONNECTION['client'].put_object(Body=synthetic_dataset_buffer.getvalue(), Bucket='classify',
                                                          Key=quote(filename_key + '_synthetic_new'))
            return_df = synthetic_data
            dataset_metrics['output_file'] = synthetic_data_path

            if model_name not in all_metrics:
                all_metrics[model_name] = [dataset_metrics]
            else:
                all_metrics[model_name].append(dataset_metrics)
    all_metrics_json = json.dumps(all_metrics)
    response = S3_CONNECTION['client'].put_object(Body=all_metrics_json, Bucket='classify',
                                                  Key=quote(filename_key + '_synthetic_metrics'), ContentType='application/json')
    return return_df

def convert_int(obj):
    if isinstance(obj, np.int64):
        return int(obj)
    raise TypeError(f"Object of type {obj.__class__.__name__} is not JSON serializable")

def get_metadata(real_data):

    type_map = dict()
    type_map['int64'] = dict()
    type_map['int64']['sdtype'] = 'numerical'
    type_map['int64']['computer_representation'] = 'Int64'

    type_map['float64'] = dict()
    type_map['float64']['sdtype'] = 'numerical'
    type_map['float64']['computer_representation'] = 'Float'

    type_map['bool'] = dict()
    type_map['bool']['sdtype'] = 'boolean'

    metadata = dict()
    metadata['columns'] = dict()
    for col in real_data.columns:
        data_type = real_data[col].dtype
        metadata['columns'][col] = type_map[str(data_type)]
    return metadata

def combine_reports(args):

    reports_path = 'report_datasets'
    combined_datasets = dict()

    onlyfiles = [f for f in listdir(reports_path) if isfile(join(reports_path, f))]
    for file_name in onlyfiles:
        dataset_id = file_name.split('_')[1]
        dataset_path = os.path.join(reports_path, file_name)
        dataset = pd.read_csv(dataset_path, index_col=None)
        if dataset_id not in combined_datasets:
            combined_datasets[dataset_id] = dataset
        else:
            combined_datasets[dataset_id] = pd.concat([combined_datasets[dataset_id], dataset], axis=0)

    for dataset_id, dataset in combined_datasets.items():
        combined_path = os.path.join(args.output_path,'combined_dataset_' + dataset_id + '.csv')
        combined_datasets[dataset_id].to_csv(combined_path, index_label='index')

def get_model_instance_metadata(model_instance):

    model_instance_map = dict()

    if 'ballanced' in model_instance:
        model_instance = model_instance.replace('ballanced_synthetic', 'ballanced-synthetic')
        model_instance = model_instance.replace('.csv', '_0.csv')
    if 'real_training' in model_instance:
        model_instance = model_instance.replace('.csv', '_0.csv')

    smodel_instance = model_instance.split('_')

    model_instance_map['id'] = smodel_instance[1]
    model_instance_map['dataset_type'] = smodel_instance[2]
    model_instance_map['dataset_method'] = smodel_instance[3]
    model_instance_map['dataset_count'] = smodel_instance[4].split('.')[0]

    return model_instance_map


def process_combine_reports(args):

    top_results = dict()
    measure_list = []
    measure_list_norm = []
    top_real = dict()

    onlyfiles = [f for f in listdir(args.output_path) if isfile(join(args.output_path, f))]
    for file_name in onlyfiles:

        #index,dataset,metric,test_auc,test_acc,test_sensitivity,test_specificity,cvt_auc,cvt_acc,cvt_sensitivity,cvt_specificity,trt_auc,trt_acc,trt_sensitivity,trt_specificity,best_score
        #test_auc,cvt_auc,trt_auc,best_score

        top_result = dict()

        ignore_list = ['index','dataset','metric']

        sfile_name = file_name.split('_')
        if sfile_name[0] == 'combined':
            dataset_id = sfile_name[2].split('.')[0]
            synthetic_metrics_path = os.path.join(args.output_path,'dataset_' + dataset_id + '_synthetic_metrics.json')
            with open(synthetic_metrics_path) as metric_file:
                synthetic_metrics = json.load(metric_file)

            file_path = os.path.join(args.output_path,file_name)
            df = pd.read_csv(file_path, index_col='index')

            for index, row in df.iterrows():
                model_metadata = get_model_instance_metadata(row['dataset'])
                model_metadata['dl_model'] = row['metric'].split('-')[0]
                model_metadata['test_auc'] = row['test_auc']
                if model_metadata['dataset_type'] == 'real':
                    if model_metadata['id'] not in top_real:
                        top_real[model_metadata['id']] = row['test_auc']
                    else:
                        if top_real[model_metadata['id']] < row['test_auc']:
                            top_real[model_metadata['id']] = row['test_auc']

                measure_list.append(model_metadata)


            '''
            #get top results
            for key in df.keys():
                if key not in ignore_list:
                    df.sort_values(by=[key], inplace=True, ascending=False)
                    metric = dict()
                    metric['metric_key'] = key
                    metric['metric_value'] = df.iloc[:1][key].values[0]

                    model_instance = df['dataset'].head(1)
                    model_instance = model_instance.values[0]
                    metric['metric_metadata'] = get_model_instance_metadata(model_instance)
                    metric['metric_metadata']['testing_score'] = metric['metric_value']
                    metric['metric_metadata']['dl_model'] = df.iloc[:1]['metric'].values[0].split('-')[0]
                    dataset_metric = metric['metric_metadata']['dataset_method']
                    if dataset_metric in synthetic_metrics:
                        metric['metric_metadata']['synthetic_score'] = synthetic_metrics[dataset_metric][0]['overall_score']

                    if key not in top_result:
                        top_result[key] = metric
                    else:
                        print('WOW')
                        exit(0)
                        if top_result[key] < metric['metric_value']:
                            top_result[key] = metric
            top_results[dataset_id] = top_result
            '''


    for measure in measure_list:
        id = measure['id']
        measure['test_auc'] = measure['test_auc'] - top_real[id]
        measure_list_norm.append(measure)

    #print(json.dumps(top_results, indent=4))

    return measure_list_norm

def process_metadata(real_data, S3_CONNECTION, filename_key):
    metadata = get_metadata(real_data)
    metadata_obj = SingleTableMetadata.load_from_dict(metadata)
    metadata_json = json.dumps(metadata)
    response = S3_CONNECTION['client'].put_object(Body=metadata_json, Bucket='classify',
                                                  Key=quote(filename_key + '_metadata'),
                                                  ContentType='application/json')
        # with open(dataset_metadata_path, "w") as outfile:
        #     json.dump(metadata, outfile, indent=4)
    return metadata_obj





