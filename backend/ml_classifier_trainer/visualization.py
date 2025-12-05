import matplotlib
from sklearn.cluster import spectral_clustering

matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
import numpy as np
from matplotlib.patches import Rectangle
from io import BytesIO
from urllib.parse import quote
from sklearn import metrics
from sklearn.decomposition import PCA


def plot_clusters(S3_CONNECTION, X, labels, filename, model_name, hasnoise=True, istestset = True, title="Cluster Visualization", ):
    # Apply PCA for dimensionality reduction
    pca = PCA(n_components=2)
    pca_data = pca.fit_transform(X)

    plt.figure(figsize=(8, 6))
    unique_labels = np.unique(labels)

    # Create colormap for clusters (excluding noise)
    n_clusters = len(unique_labels)
    if -1 in unique_labels:
        n_clusters -= 1

    colors = plt.cm.viridis(np.linspace(0, 1, n_clusters ))

    # Plot clusters using PCA-transformed data
    for i, label in enumerate(unique_labels):
        if label == -1:  # Noise points
            if hasnoise:
                plt.scatter(
                    pca_data[labels == label, 0],
                    pca_data[labels == label, 1],
                    color='gray',
                    s=50,
                    alpha=0.6,
                    edgecolors='k',
                    label='Noise'
                )
        elif -1 in unique_labels:  # offset i to account for noise
            plt.scatter(
                pca_data[labels == label, 0],
                pca_data[labels == label, 1],
                color=colors[i - 1],
                s=50,
                alpha=0.6,
                edgecolors='k',
                label=f'Cluster {label}'
            )
        else:  # no offset required
            plt.scatter(
                pca_data[labels == label, 0],
                pca_data[labels == label, 1],
                color=colors[i],
                s=50,
                alpha=0.6,
                edgecolors='k',
                label=f'Cluster {label}'
            )

    # Add explained variance to axis labels
    plt.title(title)
    plt.xlabel(f'PCA Feature 1 ({pca.explained_variance_ratio_[0]:.2%} Variance Explained)')
    plt.ylabel(f'PCA Feature 2 ({pca.explained_variance_ratio_[1]:.2%} Variance Explained)')

    plt.legend()
    plt.grid(True)

    # Save to buffer
    buffer = BytesIO()
    plt.savefig(buffer, format='png', bbox_inches='tight')

    if istestset:
        S3_CONNECTION['client'].put_object(
            Bucket='classify',
            Key=quote(filename + '_ModelTestCluster_' + model_name ),
            Body=buffer.getvalue(),
            ContentType='image/png'
        )
    else:
        S3_CONNECTION['client'].put_object(
            Bucket='classify',
            Key=quote(filename + '_ModelTrainCluster_' + model_name),
            Body=buffer.getvalue(),
            ContentType='image/png'
        )
    plt.cla()
    plt.clf()



def modelMetricHeatmap(df, S3_CONNECTION, filename, supervised, choice = 1): #Choice is either test set or training set
    try:
        if supervised:
            if choice == 2: #Training set
                subset = df[['model', 'trt_auc', 'trt_acc', 'trt_sensitivity', 'trt_specificity', 'trt_npv', 'trt_ppv', 'trt_f1score']]
            else: #test set by default
                subset = df[['model', 'test_auc', 'test_acc', 'test_sensitivity', 'test_specificity', 'test_npv', 'test_ppv', 'test_f1score']]

            if subset['test_auc'].notnull().any():
                custom_labels = ['AUC', 'Accuracy', 'Sensitivity', 'Specificity', 'NPV', 'PPV', 'F1 Score']
            else:
                subset = subset.drop(['test_auc'], axis=1)

                custom_labels = ['Accuracy', 'Sensitivity', 'Specificity', 'NPV', 'PPV', 'F1 Score']
        else:
            subset = df[['model', 'silhouette_score', 'calinski_harabasz_score', 'davies_bouldin_score']]

            custom_labels = ['Silhouette Score', 'Calinksi Harabasz Score', 'Davies Bouldin Score']


        subset = subset.set_index('model')
        g1 = subset.T #transpose dataframe
        inverted = ['davies_bouldin_score']
        plt.figure(figsize=(12, 7))
        # Row-wise scaling
        if not supervised:
            scaled_g1 = g1.copy()  # Create a copy to avoid modifying the original DataFrame

            for i in range(scaled_g1.shape[0]):
                row = scaled_g1.iloc[i]
                min_val = row.min()
                max_val = row.max()

                if max_val - min_val != 0:  # prevent divide by zero error.
                    scaled_g1.iloc[i] = (row - min_val) / (max_val - min_val)
                else:
                    scaled_g1.iloc[i] = 0  # if all values are the same, set them to zero.
            for row_index in inverted:
                if row_index in scaled_g1.index:
                    scaled_g1.loc[row_index] = 1 - scaled_g1.loc[row_index]

            ax = sns.heatmap(scaled_g1, annot=g1, cmap='RdYlGn', fmt='.3f', linewidths=0.5, yticklabels=custom_labels, cbar_kws={'ticks':[0,1]})
            ax.collections[0].colorbar.set_ticklabels(['Worse', 'Better'])  # Set colorbar labels
        else:
            ax = sns.heatmap(g1, annot=True, cmap='RdYlGn', fmt='.3f', linewidths=0.5, yticklabels=custom_labels)
        row_max = g1.idxmax(axis=1)
        row_min = g1.idxmin(axis=1)
        index = 0
        for row in row_max.index:
            if row in inverted:
                value = g1.loc[row][row_min[row]] #Lowest value in this row
            else:
                value = g1.loc[row][row_max[row]] #Highest value in this row
            column_names = g1.columns[g1.loc[row] == value].tolist() #Get all models with the same value in that row
            for column in column_names:
                position = g1.columns.get_loc(column)
                ax.add_patch(Rectangle((position+0.05, index+0.05), 0.9, 0.9, fill=False, edgecolor='black', lw=3)) #Add rectangle to each of the highest values
            index += 1
        ax.set_xticklabels(ax.get_xticklabels(), rotation=30, ha='right')
        plt.title('Accuracy Metrics and Models')
        plt.xlabel('Model')
        plt.ylabel('Accuracy Metric')
        plt.yticks(rotation=0)
        buffer = BytesIO()
        plt.savefig(buffer, format='png', bbox_inches='tight')
        buffer.seek(0)
        S3_CONNECTION['client'].put_object(
            Bucket='classify',
            Key=quote(filename + '_ModelMetricHeatmap'),
            Body=buffer.getvalue(),
            ContentType='image/png'
        )
        plt.close()
    except Exception as e:
        print(e)
    # if task is None:
    #     plt.show()
    # else:
    #     task.logger.report_matplotlib_figure(title="Models and Metrics", series=filename, figure=plt)
    #     image_name = filename+'_ModelMetricHeatmap.png'
    #     plt.savefig(image_name, bbox_inches='tight')
    #     task.upload_artifact(image_name, image_name)
    #     plt.close()
        #plt.savefig('../../25k-website-frontend/classify/visualizations/'+filename+'_ModelMetricHeatmap.png', bbox_inches='tight')
    # plt.savefig('resultModelMetricHeatmap.png', bbox_inches='tight')

def modelMetricHeatmapMulticlass(df, S3_CONNECTION, filename): #Choice is either test set or training set
    try:
        subset = df[['model', 'test_auc', 'test_acc', 'test_kappa', 'test_sensitivity', 'test_specificity', 'test_f1score', 'trt_auc', 'trt_acc', 'trt_kappa', 'trt_sensitivity', 'trt_specificity', 'trt_f1score']]

        if subset['test_auc'].notnull().any():
            custom_labels = ['Test AUC', 'Test Accuracy', 'Test Kappa', 'Test Sensitivity', 'Test Specificity', 'Test F1 Score', 'Training AUC', 'Training Accuracy', 'Training Kappa', 'Training Sensitivity', 'Training Specificity', 'Training F1 Score']
        else:
            subset = subset.drop(['test_auc', 'trt_auc'], axis=1)

            custom_labels = ['Test Accuracy', 'Test Kappa', 'Test Precision', 'Test Recall', 'Test F1 Score', 'Training Accuracy', 'Training Kappa', 'Training Precision', 'Training Recall', 'Training F1 Score']
        subset = subset.set_index('model')
        g1 = subset.T #transpose dataframe
        plt.figure(figsize=(12, 7))
        ax = sns.heatmap(g1, annot=True, cmap='RdYlGn', fmt='.3f', linewidths=0.5, yticklabels=custom_labels)
        row_max = g1.idxmax(axis=1)
        index = 0
        for row in row_max.index:
            value = g1.loc[row][row_max[row]] #Highest value in this row
            column_names = g1.columns[g1.loc[row] == value].tolist() #Get all models with the same value in that row
            for column in column_names:
                position = g1.columns.get_loc(column)
                ax.add_patch(Rectangle((position+0.05, index+0.05), 0.9, 0.9, fill=False, edgecolor='black', lw=3)) #Add rectangle to each of the highest values
            index += 1
        ax.set_xticklabels(ax.get_xticklabels(), rotation=30, ha='right')
        plt.title('Accuracy Metrics and Models')
        plt.xlabel('Model')
        plt.ylabel('Accuracy Metric')
        plt.yticks(rotation=0)
        buffer = BytesIO()
        plt.savefig(buffer, format='png', bbox_inches='tight')
        buffer.seek(0)
        S3_CONNECTION['client'].put_object(
            Bucket='classify',
            Key=quote(filename + '_ModelMetricHeatmapMulticlass'),
            Body=buffer.getvalue(),
            ContentType='image/png'
        )
        plt.close()
        # if task is None:
        #     plt.show()
        # else:
        #     task.logger.report_matplotlib_figure(title="Models and Metrics Multiclass", series=filename, figure=plt)
        #     image_name = filename + '_ModelMetricHeatmapMulticlass.png'
        #     plt.savefig(image_name, bbox_inches='tight')
        #     task.upload_artifact(image_name, image_name)
        #     #plt.savefig('../../25k-website-frontend/classify/visualizations/'+filename+'_ModelMetricHeatmapMulticlass.png', bbox_inches='tight')
        #     plt.close()
        #plt.savefig('resultModelMetricHeatmap.png', bbox_inches='tight')
    except Exception as e:
        print(f"error: {e}")

def shapHeatmap(df, S3_CONNECTION, filename):
    model_names = df['model'].tolist()
    df = df.drop(['dataset', 'metric', 'test_auc', 'test_acc', 'test_sensitivity', 'test_specificity', 'test_npv',
                  'test_ppv', 'cvt_auc', 'cvt_acc', 'cvt_sensitivity', 'cvt_specificity', 'trt_auc', 'trt_acc',
                  'trt_sensitivity', 'trt_specificity', 'trt_npv', 'trt_ppv', 'best_score', 'n_train', 'n_test',
                  'features_used', 'model'], axis=1)
    plt.figure(figsize=(12, 7))
    ax = sns.heatmap(df, annot=True, cmap='RdYlGn', fmt='.3f', linewidths=0.5, yticklabels=model_names) #, yticklabels=custom_labels
    row_max = df.idxmax(axis=1)
    index = 0
    for row in row_max.index:
        value = df.loc[row][row_max[row]] #Highest value in this row
        column_names = df.columns[df.loc[row] == value].tolist() #Get all models with the same value in that row
        for column in column_names:
            position = df.columns.get_loc(column)
            ax.add_patch(Rectangle((position+0.05, index+0.05), 0.9, 0.9, fill=False, edgecolor='black', lw=3)) #Add rectangle to each of the highest values
        index += 1
    ax.set_xticklabels(ax.get_xticklabels(), rotation=30, ha='right')
    plt.title('SHAP Scores for Each Model')
    plt.xlabel('Feature')
    plt.ylabel('Model')
    plt.yticks(rotation=0)
    buffer = BytesIO()
    plt.savefig(buffer, format='png', bbox_inches='tight')
    buffer.seek(0)
    S3_CONNECTION['client'].put_object(
        Bucket='classify',
        Key=quote(filename + '_SHAPHeatmap'),
        Body=buffer.getvalue(),
        ContentType='image/png'
    )
    plt.close()
    # if task is None:
    #     plt.show()
    # else:
    #     task.logger.report_matplotlib_figure(title="SHAP", series=filename, figure=plt)
    #     image_name = filename + '_SHAPHeatmap.png'
    #     plt.savefig(image_name, bbox_inches='tight')
    #     task.upload_artifact(image_name, image_name)
    #     #plt.savefig('../../25k-website-frontend/classify/visualizations/'+filename+'_SHAPHeatmap.png', bbox_inches='tight')
    #     plt.close()
    #plt.savefig('resultSHAPHeatmap.png', bbox_inches='tight')

def trueFalseRates(df, S3_CONNECTION, filename, choice=1): #Choice is either test set, cv set, or training set
    if choice == 2: #Training set
        data = df[['model', 'trt_sensitivity', 'trt_specificity']]
        g1 = data.groupby(['model']).mean()
        g1['tpr'] = g1['trt_sensitivity']
        g1['fpr'] = 1 - g1['trt_specificity']
        g1['tnr'] = g1['trt_specificity']
        g1['fnr'] = 1 - g1['trt_sensitivity']
        g1 = g1.drop('trt_sensitivity', axis=1)
        g1 = g1.drop('trt_specificity', axis=1)
    elif choice == 3: #Cross validation set
        data = df[['model', 'cvt_sensitivity', 'cvt_specificity']]
        g1 = data.groupby(['model']).mean()
        g1['tpr'] = g1['cvt_sensitivity']
        g1['fpr'] = 1 - g1['cvt_specificity']
        g1['tnr'] = g1['cvt_specificity']
        g1['fnr'] = 1 - g1['cvt_sensitivity']
        g1 = g1.drop('cvt_sensitivity', axis=1)
        g1 = g1.drop('cvt_specificity', axis=1)
    else: #test set by default
        data = df[['model', 'test_sensitivity', 'test_specificity']]
        g1 = data.groupby(['model']).mean()
        g1['tpr'] = g1['test_sensitivity']
        g1['fpr'] = 1 - g1['test_specificity']
        g1['tnr'] = g1['test_specificity']
        g1['fnr'] = 1 - g1['test_sensitivity']
        g1 = g1.drop('test_sensitivity', axis=1)
        g1 = g1.drop('test_specificity', axis=1)
    bar_width = 0.15
    index = np.arange(len(g1))
    plt.figure(figsize=(12, 7))
    plt.bar(index, g1['tpr'], width=bar_width, label='True Positive', color='blue')
    plt.bar(index, g1['fnr'], bottom=g1['tpr'], width=bar_width, label='False Negative', color='red')
    plt.bar(index + 2*bar_width, g1['tnr'], width=bar_width, label='True Negative', color='green')
    plt.bar(index + 2*bar_width, g1['fpr'], bottom=g1['tnr'], width=bar_width, label='False Positive', color='orange')

    plt.xlabel('Models')
    plt.ylabel('Rate')
    plt.title('Rates for Each Model')
    plt.xticks(index+bar_width, g1.index)
    plt.xticks(rotation=20)
    plt.legend(bbox_to_anchor=(1, 1.11), loc='best', ncol=2)
    buffer = BytesIO()
    plt.savefig(buffer, format='png', bbox_inches='tight')
    buffer.seek(0)
    S3_CONNECTION['client'].put_object(
        Bucket='classify',
        Key=quote(filename + '_TrueFalseRates'),
        Body=buffer.getvalue(),
        ContentType='image/png'
    )
    plt.close()
    # if task is None:
    #     plt.show()
    # else:
    #     task.logger.report_matplotlib_figure(title="True False Positive Negative", series=filename, figure=plt)
    #     image_name = filename + '_TrueFalseRates.png'
    #     plt.savefig(image_name, bbox_inches='tight')
    #     task.upload_artifact(image_name, image_name)
    #     #plt.savefig('../../25k-website-frontend/classify/visualizations/'+filename+'_TrueFalseRates.png', bbox_inches='tight')
    #     plt.close()
    #plt.savefig('resultTrueFalseRates.png', bbox_inches='tight')

def newbars(originaldf, S3_CONNECTION, filename, multiclass): #Choice is either test set, cv set, or training set

    # each model should have 6 bars for auc acc sensitivity , specificty, ppv
    df = originaldf.copy()

    if multiclass:
        columns = ['cvt_acc', 'cvt_auc', 'cvt_sensitivity', 'cvt_specificity', 'cvt_f1score']
    else:
        columns = ['cvt_acc', 'cvt_sensitivity', 'cvt_specificity','cvt_auc', 'cvt_ppv', 'cvt_npv', 'cvt_f1score']


    for col in columns:
        df[col] = df[col].replace("N/A", '0 ± 0')  # Replace "N/A" with a default format
        split_values = df[col].astype(str).str.split(" ± ", expand=True)

        df[col] = split_values[0].astype(float)  # Extract X as float
        df[f"{col}_err"] = split_values[1].astype(float)  # Extract Y as a new column



    data = df[['model', 'test_auc', 'trt_auc','cvt_auc', 'cvt_auc_err']]

    g1 = data.groupby(['model']).mean()


    #g1['tpr'] = g1['trt_sensitivity']
    #g1['fpr'] = 1 - g1['trt_specificity']
    #g1['tnr'] = g1['trt_specificity']
    #g1['fnr'] = 1 - g1['trt_sensitivity']
    #g1 = g1.drop('trt_sensitivity', axis=1)
    #g1 = g1.drop('trt_specificity', axis=1)
    if 'spectralclustering' in g1.index:
        g1 = g1.drop('spectralclustering', axis=0)
    if 'kmeans' in g1.index:
        g1 = g1.drop('kmeans', axis=0)
    bar_width = 0.15
    index = np.arange(len(g1))

    plt.figure(figsize=(12, 7))
    plt.bar(index - 0.5*bar_width, g1['test_auc'], width=bar_width, label='Test AUC', color='blue')
    plt.bar(index + 1*bar_width, g1['trt_auc'], width=bar_width, label='Train AUC', color='green')
    plt.bar(index + 2.5* bar_width, g1['cvt_auc'], width=bar_width, label='Cross Validation AUC', color='purple', yerr=g1['cvt_auc_err'], capsize=5)

    plt.xlabel('Models')
    plt.ylabel('Rate')
    plt.title('Rates for Each Model')
    plt.xticks(index+bar_width, g1.index)
    plt.xticks(rotation=20)
    plt.legend(bbox_to_anchor=(1, 1.11), loc='best', ncol=2)
    buffer = BytesIO()
    plt.savefig(buffer, format='png', bbox_inches='tight')
    buffer.seek(0)
    S3_CONNECTION['client'].put_object(
        Bucket='classify',
        Key=quote(filename + '_TrainTestCV'),
        Body=buffer.getvalue(),
        ContentType='image/png'
    )
    plt.close()
    # if task is None:
    #     plt.show()
    # else:
    #     task.logger.report_matplotlib_figure(title="True False Positive Negative", series=filename, figure=plt)
    #     image_name = filename + '_TrueFalseRates.png'
    #     plt.savefig(image_name, bbox_inches='tight')
    #     task.upload_artifact(image_name, image_name)
    #     #plt.savefig('../../25k-website-frontend/classify/visualizations/'+filename+'_TrueFalseRates.png', bbox_inches='tight')
    #     plt.close()
    #plt.savefig('resultTrueFalseRates.png', bbox_inches='tight')

def createROC(positive_rates, S3_CONNECTION, filename, clusteringmodels): #Create overall ROC to compare all models

    positive_rates = {k: v for k, v in positive_rates.items() if k not in clusteringmodels}

    model_aucs = [
        (model, metrics.auc(positive_rates[model]['fpr'], positive_rates[model]['tpr'])) for model in positive_rates
    ]
    model_aucs = sorted(model_aucs, key=lambda x: x[1])
    plt.figure(figsize=(12, 7))
    plt.plot([0, 1], [0, 1], 'k--')
    for i, (model, auc) in enumerate(model_aucs):
        plt.plot(positive_rates[model]['fpr'], positive_rates[model]['tpr'], label=model+' (area = %0.3f)' % auc, color=f"C{i}")

    plt.xlim([0.0, 1.0])
    plt.ylim([0.0, 1.05])
    plt.xlabel('False Positive Rate')
    plt.ylabel('True Positive Rate')
    plt.title('ROC Curve Overall')
    plt.legend(loc="lower right")
    buffer = BytesIO()
    plt.savefig(buffer, format='png', bbox_inches='tight')
    buffer.seek(0)
    S3_CONNECTION['client'].put_object(
        Bucket='classify',
        Key=quote(filename + '_ROC_curve'),
        Body=buffer.getvalue(),
        ContentType='image/png'
    )
    plt.close()

def trainTestCVComparison(df, S3_CONNECTION, filename, multiclass):
    noauc = True
    columns = None
    if len(df[df['cvt_auc'] != 'N/A']) == 1:
        error_bars = True
    else:
        error_bars = False

    if df['test_auc'].notnull().any():
        noauc = False
        if multiclass:
            test = df[['test_auc', 'test_acc', 'test_precision', 'test_recall']]
            cv = df[['cvt_auc', 'cvt_acc', 'cvt_precision', 'cvt_recall']]
            columns = ['cvt_auc', 'cvt_acc', 'cvt_precision', 'cvt_recall']
            train = df[['trt_auc', 'trt_acc', 'trt_precision', 'trt_recall']]
        else:
            test = df[['test_auc', 'test_acc', 'test_sensitivity', 'test_specificity', 'test_ppv', 'test_npv']]
            cv = df[['cvt_auc', 'cvt_acc', 'cvt_sensitivity', 'cvt_specificity', 'cvt_ppv', 'cvt_npv']]
            columns = ['cvt_auc', 'cvt_acc', 'cvt_sensitivity', 'cvt_specificity', 'cvt_ppv', 'cvt_npv']
            train = df[['trt_auc', 'trt_acc', 'trt_sensitivity', 'trt_specificity', 'trt_ppv', 'trt_npv']]
    else:
        if multiclass:
            test = df[[ 'test_acc', 'test_precision', 'test_recall']]
            cv = df[['cvt_acc', 'cvt_precision', 'cvt_recall']]
            columns = ['cvt_acc', 'cvt_precision', 'cvt_recall']
            train = df[['trt_acc', 'trt_precision', 'trt_recall']]
        else:
            test = df[['test_acc', 'test_sensitivity', 'test_specificity', 'test_ppv', 'test_npv']]
            cv = df[['cvt_acc', 'cvt_sensitivity', 'cvt_specificity', 'cvt_ppv', 'cvt_npv']]
            columns = ['cvt_acc', 'cvt_sensitivity', 'cvt_specificity', 'cvt_ppv', 'cvt_npv']
            train = df[[ 'trt_acc', 'trt_sensitivity', 'trt_specificity', 'trt_ppv', 'trt_npv']]

    cvmoes = []
    for col in columns:
        df[col] = df[col].replace("N/A", '0 ± 0')
        splitstring = df[col].astype(str).str.split(" ± ")
        splitstring = splitstring[0]
        df[col] = df[col].astype(str).str.split(" ± ").str[0].astype(float)
        cvmoes.append(float(splitstring[1]))


    cv = df[columns]
    test_avg = test.mean().tolist() #Get average of each metric for test/cv/train
    cv_avg = cv.mean().tolist()
    train_avg = train.mean().tolist()
    bar_width = 0.15
    index = np.arange(len(test_avg))
    plt.figure(figsize=(12, 7))
    plt.bar(index, test_avg, width=bar_width, label='Test Set', color='blue')
    if error_bars:
        plt.bar(index + bar_width, cv_avg, width=bar_width, label='Cross-Validation', color='green', yerr=cvmoes, capsize=5)
    else:
        plt.bar(index + bar_width, cv_avg, width=bar_width, label='Cross-Validation', color='green')
    plt.bar(index + 2 * bar_width, train_avg, width=bar_width, label='Training Set', color='purple')
    plt.xlabel('Metrics')
    plt.ylabel('Performance')
    plt.title('Train/Test/CV Comparison')
    if multiclass:
        labels = ['AUC', 'Accuracy', 'Precision', 'Recall']
    else:
        labels = ['AUC', 'Accuracy', 'Sensitivity', 'Specificity', 'PPV', 'NPV']

    if noauc:
        labels = labels[1:]
    plt.xticks(index + bar_width, labels)
    plt.legend(loc='best', ncol=3)
    buffer = BytesIO()
    plt.savefig(buffer, format='png', bbox_inches='tight')
    buffer.seek(0)
    S3_CONNECTION['client'].put_object(
        Bucket='classify',
        Key=quote(filename + '_TrainTestCV'),
        Body=buffer.getvalue(),
        ContentType='image/png'
    )
    plt.close()
    # if task is None:
    #     plt.show()
    # else:
    #     task.logger.report_matplotlib_figure(title="Train vs Test vs CV", series=filename, figure=plt)
    #     image_name = filename + '_TrainTestCV.png'
    #     plt.savefig(image_name, bbox_inches='tight')
    #     task.upload_artifact(image_name, image_name)
    #     #plt.savefig('../../25k-website-frontend/classify/visualizations/'+filename+'_TrainTestCV.png', bbox_inches='tight')
    #     plt.close()
    #plt.savefig('resultTrainTestCV.png', bbox_inches='tight')


def bestScore(df, S3_CONNECTION, filename):
    df = df[['model', 'best_score']]
    #Get the average best score for each model and sort by it
    g1 = df.groupby(['model'])['best_score'].mean().reset_index(name='mean').sort_values(['mean'], ascending=False)
    g1 = g1.set_index('model')
    ax = g1.plot(kind='bar', title='Best Score for Each Model', ylabel='Best Score', xlabel='Model', figsize=(12, 7))
    ax.set_xticklabels(ax.get_xticklabels(), rotation=20, ha='right')
    buffer = BytesIO()
    plt.savefig(buffer, format='png', bbox_inches='tight')
    buffer.seek(0)
    S3_CONNECTION['client'].put_object(
        Bucket='classify',
        Key=quote(filename + '_BestScore'),
        Body=buffer.getvalue(),
        ContentType='image/png'
    )
    plt.close()
    # if task is None:
    #     plt.show()
    # else:
    #     task.logger.report_matplotlib_figure(title="Best Parameter Tuning Score by Model", series=filename, figure=plt)
    #     image_name = filename + '_BestScore.png'
    #     plt.savefig(image_name, bbox_inches='tight')
    #     task.upload_artifact(image_name, image_name)
    #     #plt.savefig('../../25k-website-frontend/classify/visualizations/'+filename+'_BestScore.png', bbox_inches='tight')
    #     plt.close()
    #plt.savefig('resultBestScore.png', bbox_inches='tight')