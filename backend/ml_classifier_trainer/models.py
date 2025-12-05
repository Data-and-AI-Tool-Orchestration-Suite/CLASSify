import matplotlib
import requests
from imblearn.over_sampling import RandomOverSampler
from imblearn.under_sampling import NearMiss
from sklearn.cluster import SpectralClustering, spectral_clustering, HDBSCAN
import pyamg
import sys
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os

import traceback
import math
from functools import partial

from imblearn.ensemble import BalancedBaggingClassifier
from joblib import dump, load
from sklearn.feature_selection import RFECV, mutual_info_classif
from sklearn.linear_model import SGDClassifier, LogisticRegression
from sklearn.model_selection import cross_validate, cross_val_score
from sklearn.experimental import enable_halving_search_cv  # noqa
from sklearn.model_selection import train_test_split
from sklearn.metrics import confusion_matrix, make_scorer, recall_score, roc_curve, f1_score, average_precision_score, roc_auc_score
from sklearn import metrics
import pandas as pd
import numpy as np

from synthesize import build_dataset
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.neighbors import KNeighborsClassifier
import time
import optuna
import glob
from s3transfer import S3Transfer
import boto3
from io import StringIO, BytesIO
from urllib.parse import quote

# from sklearn.experimental import enable_hist_gradient_boosting  # noqa
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier

from sklearn.svm import SVC
# from sklearn.ensemble import BaggingClassifier
from itertools import combinations

from sklearn.preprocessing import MinMaxScaler, StandardScaler, label_binarize, LabelEncoder
from sklearn.model_selection import RandomizedSearchCV, GridSearchCV
from clearml import Logger
from sklearn.tree import DecisionTreeClassifier
import statistics
import json

from tabpfn import TabPFNClassifier
from xgboost import XGBClassifier

from visualization import modelMetricHeatmap, trainTestCVComparison, trueFalseRates, bestScore, createROC, \
    plot_clusters, newbars, modelMetricHeatmapMulticlass

from scipy.optimize import linear_sum_assignment


# shap
import shap

from sklearn.cluster import KMeans, SpectralClustering
import seaborn as sns
from scipy.optimize import linear_sum_assignment
import hdbscan


from sklearn.metrics import confusion_matrix, accuracy_score, cohen_kappa_score, precision_recall_fscore_support
from sklearn.metrics import silhouette_score, adjusted_rand_score, normalized_mutual_info_score, davies_bouldin_score, \
    calinski_harabasz_score, v_measure_score, fowlkes_mallows_score



def log_to_file(message, file):
    with open(file, "a", encoding="utf-8") as f:
        print(message, file=f)


def cv_ppv_score(y_true, y_pred):
    """Calculate Positive Predictive Value (PPV)."""
    tp = np.sum((y_true == 1) & (y_pred == 1))
    fp = np.sum((y_true == 0) & (y_pred == 1))
    return tp / (tp + fp) if (tp + fp) > 0 else 0

def cv_npv_score(y_true, y_pred):
    """Calculate Negative Predictive Value (NPV)."""
    tn = np.sum((y_true == 0) & (y_pred == 0))
    fn = np.sum((y_true == 1) & (y_pred == 0))
    return tn / (tn + fn) if (tn + fn) > 0 else 0

def mean_confidence_interval(data, confidence=0.95):
    """
    Returns the mean and the margin of error for the
    given data at the specified confidence level.
    Uses z=1.96 for large-sample 95% CI by default.
    """
    # Convert to numpy array if needed
    data = np.array(data)
    # Sample size
    n = len(data)
    # Mean of the data
    mean = np.mean(data)
    # Standard deviation (using sample standard deviation, ddof=1)
    sd = np.std(data, ddof=1)
    # Standard error of the mean
    sem = sd / math.sqrt(n)

    # z-score for 95% CI (large sample approximation)
    z = 1.96

    # Margin of error
    margin_of_error = z * sem

    return mean, margin_of_error

def multiclass_specificity(y_true, y_pred):
    cm = confusion_matrix(y_true, y_pred)
    TN = []
    FP = []
    for i in range(len(cm)):
        tn = np.sum(np.delete(np.delete(cm, i, axis=0), i, axis=1))
        fp = np.sum(np.delete(cm[:, i], i))
        TN.append(tn)
        FP.append(fp)
    specificity_per_class = np.array(TN) / (np.array(TN) + np.array(FP))
    return np.mean(specificity_per_class)

def multiclass_npv(y_true, y_pred):
    conf_mat = confusion_matrix(y_true, y_pred)
    n_classes = conf_mat.shape[0]
    npvs = []

    for i in range(n_classes):
        tn = np.sum(conf_mat) - np.sum(conf_mat[i, :]) - np.sum(conf_mat[:, i]) + conf_mat[i, i]
        fn = np.sum(conf_mat[i, :]) - conf_mat[i, i]
        if (tn + fn) == 0:
            npvs.append(0.0)  # Handle divide by zero case.
        else:
            npvs.append(tn / (tn + fn))

    weighted_npv = np.mean(npvs)
    return weighted_npv

def do_cross_validate(X, y, model, folds, repeats):
    multiclass = len(set(y)) > 2
    if not multiclass:
        specificity = make_scorer(recall_score, pos_label=0)
        npv = make_scorer(cv_npv_score)
        f1score = make_scorer(f1_score)

        scoring = {
            'ppv': 'precision',
            'sensitivity': 'recall',
            'roc_auc': 'roc_auc',
            'accuracy': 'accuracy',
            'f1score': f1score,
            'specificity': specificity,
            'npv': npv
        }
    else:
        specificity = make_scorer(multiclass_specificity)
        npv = make_scorer(multiclass_npv)

        # scoring = {
        #     'precision_macro': 'precision_macro',
        #     'recall_macro': 'recall_macro',
        #     'roc_auc_ovr_weighted': 'roc_auc_ovr_weighted',
        #     'accuracy': 'accuracy',
        #     'f1_macro': 'f1_macro',
        #     'specificity': specificity,
        # }

        scoring = {
            'ppv': 'precision_macro',
            'sensitivity': 'recall_macro',
            'roc_auc': 'roc_auc_ovr_weighted',
            'accuracy': 'accuracy',
            'f1score': 'f1_macro',
            'specificity': specificity,
            'npv': npv
        }

    fulltestrecall = []
    fulltest_specificity = []
    fulltest_roc_auc = []
    fulltest_accuracy = []
    fulltest_ppv = []
    fulltest_npv = []
    fulltest_f1 = []
    for x in range(repeats):
        scores = cross_validate(model, X, y, n_jobs=-1, cv=folds, scoring=scoring)

        # full lists for CI caclculations
        fulltestrecall.extend(scores['test_sensitivity'])
        fulltest_specificity.extend(scores['test_specificity'])
        fulltest_roc_auc.extend(scores['test_roc_auc'])
        fulltest_accuracy.extend(scores['test_accuracy'])
        fulltest_ppv.extend(scores['test_ppv'])
        fulltest_npv.extend(scores['test_npv'])

        fulltest_f1.extend(scores['test_f1score'])

    cv_sensitivity, cv_sensitivity_moe = mean_confidence_interval(fulltestrecall)
    cv_specificity, cv_specificity_moe = mean_confidence_interval(fulltest_specificity)
    cv_auc, cv_auc_moe = mean_confidence_interval(fulltest_roc_auc)
    cv_acc, cv_acc_moe = mean_confidence_interval(fulltest_accuracy)
    cv_ppv, cv_ppv_moe = mean_confidence_interval(fulltest_ppv)
    cv_npv, cv_npv_moe = mean_confidence_interval(fulltest_npv)
    cv_f1score, cv_f1score_moe = mean_confidence_interval(fulltest_f1)

    return cv_sensitivity, cv_sensitivity_moe, cv_specificity, cv_specificity_moe, cv_auc, cv_auc_moe, cv_acc, cv_acc_moe, cv_ppv, cv_ppv_moe, cv_npv, cv_npv_moe, cv_f1score, cv_f1score_moe
def hungarianalgorithm(model, X, y,):


    labels = model.labels_

    test_pred = labels

    # if canproba:
    #     if not testset:
    #         test_pred_proba = hdbscan.all_points_membership_vectors(model)
    #
    #     else:
    #         parentvector = hdbscan.prediction.approximate_predict(model, X)
    #         test_pred = parentvector[0]
    #         test_pred_proba = parentvector[1]
    # else:

    Xdataframe = pd.DataFrame(X)
    numrows = len(Xdataframe)
    y_true = y
    n_clusters = len(set(np.unique(labels)))
    y_pred = test_pred
    unique_labels = np.unique(y_true)
    # Build the cost matrix.
    cost_matrix = np.zeros((n_clusters, n_clusters), dtype=int)
    for i in range(n_clusters):
        for j, label in enumerate(unique_labels):
            cost_matrix[i, j] = np.sum((y_pred == i) & (y_true == label))

    # Use the Hungarian algorithm to find the best mapping.
    row_ind, col_ind = linear_sum_assignment(-cost_matrix)
    label_mapping = {row: unique_labels[col] for row, col in zip(row_ind, col_ind)}

    # Map the predicted labels to the true labels.
    y_pred_mapped = np.array([label_mapping[cluster] for cluster in y_pred])



    # if canproba:
    #     reordered_test_pred_proba = test_pred_proba[:, [mapping[i] for i in range(test_pred_proba.shape[1])]]
    #     test_pred_proba = reordered_test_pred_proba
    return y_pred_mapped


def clusterscoring(model, X, y, testset, model_name, S3_CONNECTION, filename, plot, args, output_f):
    goal = args.parameter_goal
    if y is None:

        try:
            test_pred = model.labels_
            if len(np.unique(test_pred[test_pred != -1])) < 2: #There are not two valid clusters, so return -1
                return -1

            if goal == 'silhouette_score':
                return metrics.silhouette_score(X, test_pred)

            elif goal == 'calinski_harabasz_score':
                return metrics.calinski_harabasz_score(X, test_pred)

            elif goal == 'davies_bouldin_score':

                return metrics.davies_bouldin_score(X, test_pred)
            else:
                log_to_file(f"Unknown metric '{goal}'. Defaulting to silhouette score.", file=output_f)
                return metrics.silhouette_score(X, test_pred)
        except Exception as e:
            log_to_file(f"Error in scoring: {e}", file=output_f)


    else:

        test_pred=hungarianalgorithm(model, X, y)


        try:
            if goal == 'accuracy':
                return metrics.accuracy_score(y, test_pred)

            elif goal == 'f1_macro':
                return metrics.f1_score(y, test_pred, average='macro')
            elif goal == 'precision_macro':
                return metrics.precision_score(y, test_pred, average='macro')
            elif goal == 'recall_macro':
                return metrics.recall_score(y, test_pred, average='macro')
            # elif goal == 'recall_weighted':
            #     return metrics.recall_score(y, test_pred, average='weighted')
            # elif goal == 'jaccard':
            #     return metrics.jaccard_score(y, test_pred)
            # elif goal == 'jaccard_micro':
            #     return metrics.jaccard_score(y, test_pred, average='micro')
            # elif goal == 'jaccard_macro':
            #     return metrics.jaccard_score(y, test_pred, average='macro')
            # elif goal == 'jaccard_weighted':
            #     return metrics.jaccard_score(y, test_pred, average='weighted')

            #
            # # ---------------------------------------------
            # # Clustering metrics (predictions only)
            # # ---------------------------------------------
            # elif goal == 'adjusted_mutual_info_score':
            #     return metrics.adjusted_mutual_info_score(y, test_pred)
            # elif goal == 'adjusted_rand_score':
            #     return metrics.adjusted_rand_score(y, test_pred)
            # elif goal == 'completeness_score':
            #     return metrics.completeness_score(y, test_pred)
            # elif goal == 'fowlkes_mallows_score':
            #     return metrics.fowlkes_mallows_score(y, test_pred)
            # elif goal == 'homogeneity_score':
            #     return metrics.homogeneity_score(y, test_pred)
            # elif goal == 'mutual_info_score':
            #     return metrics.mutual_info_score(y, test_pred)
            # elif goal == 'normalized_mutual_info_score':
            #     return metrics.normalized_mutual_info_score(y, test_pred)
            # elif goal == 'rand_score':
            #     return metrics.rand_score(y, test_pred)
            # elif goal == 'v_measure_score':
            #     return metrics.v_measure_score(y, test_pred)
            #
            # # ---------------------------------------------
            # # Regression metrics (predictions only)
            # # ---------------------------------------------
            # elif goal == 'explained_variance':
            #     return metrics.explained_variance_score(y, test_pred)
            # elif goal == 'neg_max_error':
            #     return -metrics.max_error(y, test_pred)
            # elif goal == 'neg_mean_absolute_error':
            #     return -metrics.mean_absolute_error(y, test_pred)
            # elif goal == 'neg_mean_squared_error':
            #     return -metrics.mean_squared_error(y, test_pred)
            # elif goal == 'neg_root_mean_squared_error':
            #     # mean_squared_error(..., squared=False) is RMSE; we negate it here.
            #     return -metrics.mean_squared_error(y, test_pred, squared=False)
            # elif goal == 'neg_mean_squared_log_error':
            #     return -metrics.mean_squared_log_error(y, test_pred)
            # elif goal == 'neg_root_mean_squared_log_error':
            #     # scikit-learn doesn't have a built-in "root_mean_squared_log_error"
            #     # function prior to 1.3, so you might have to do your own sqrt:
            #     msle = metrics.mean_squared_log_error(y, test_pred)
            #     return -msle ** 0.5  # "root" the MSLE, then negate
            # elif goal == 'neg_median_absolute_error':
            #     return -metrics.median_absolute_error(y, test_pred)
            # elif goal == 'r2':
            #     return metrics.r2_score(y, test_pred)
            # elif goal == 'neg_mean_poisson_deviance':
            #     return -metrics.mean_poisson_deviance(y, test_pred)
            # elif goal == 'neg_mean_gamma_deviance':
            #     return -metrics.mean_gamma_deviance(y, test_pred)
            # elif goal == 'neg_mean_absolute_percentage_error':
            #     return -metrics.mean_absolute_percentage_error(y, test_pred)
            # elif goal == 'd2_absolute_error_score':
            #     return metrics.d2_absolute_error_score(y, test_pred)
            #
            #     # ---------------------------------------------
            #     # Clustering Metrics Requiring Feature Data (X)
            #     # ---------------------------------------------
            # elif goal == 'silhouette_score':
            #     return metrics.silhouette_score(X, test_pred)
            #
            # elif goal == 'calinski_harabasz_score':
            #     return metrics.calinski_harabasz_score(X, test_pred)
            #
            # elif goal == 'davies_bouldin_score':
            #     return metrics.davies_bouldin_score(X, test_pred)


                # ---------------------------------------------
                # Clustering metrics (predictions only)
                # ---------------------------------------------
            # keep for unsupervised
            # elif goal == 'adjusted_mutual_info_score':
            #     return metrics.adjusted_mutual_info_score(y, test_pred)
            # elif goal == 'adjusted_rand_score':
            #     return metrics.adjusted_rand_score(y, test_pred)
            # elif goal == 'completeness_score':
            #     return metrics.completeness_score(y, test_pred)
            # elif goal == 'fowlkes_mallows_score':
            #     return metrics.fowlkes_mallows_score(y, test_pred)
            # elif goal == 'homogeneity_score':
            #     return metrics.homogeneity_score(y, test_pred)
            # elif goal == 'mutual_info_score':
            #     return metrics.mutual_info_score(y, test_pred)
            # elif goal == 'normalized_mutual_info_score':
            #     return metrics.normalized_mutual_info_score(y, test_pred)
            # elif goal == 'rand_score':
            #     return metrics.rand_score(y, test_pred)
            # elif goal == 'v_measure_score':
            #     return metrics.v_measure_score(y, test_pred)

                # ---------------------------------------------
                # Clustering Metrics Requiring Feature Data (X)
                # ---------------------------------------------
            elif goal == 'silhouette_score':
                return metrics.silhouette_score(X, test_pred)

            elif goal == 'calinski_harabasz_score':
                return metrics.calinski_harabasz_score(X, test_pred)

            elif goal == 'davies_bouldin_score':
                return metrics.davies_bouldin_score(X, test_pred)


            else:
                log_to_file(f"Unknown metric '{goal}'. Defaulting to f1_macro.", file=output_f)
                return metrics.f1_score(y, test_pred, average='macro')
        except Exception as e:
            log_to_file(f"Error in scoring: {e}", file=output_f)



def hasclustermodel(args):

    result = total = 0

    # 5. LOOP THROUGH EACH SELECTED MODEL TO TRAIN AND EVALUATE
    for i, model in enumerate(args.train_group):
        if model in clusteringmodels:
            result = result + 1
        else:
            total = total + 1

    return result, total


### WORKING
def clusteringstats(model, X, y, testset, model_name, S3_CONNECTION, filename, alignedlabels, args = None, plot = True):

    sensitivity = specificity = acc = ap = kappa = npv = ppv = fpr = tpr = noAUC = 0
    f1score = silhouette = ari = nmi = davies_bouldin = calinski_harabasz = v_measure = fmi = -1  # Default when not applicable
    if y is not None:
        test_pred = alignedlabels
        multiclass =  len(set(test_pred)) > 2
    else:
        test_pred = model.labels_
    # Compute clustering metrics
    try:
        if len(np.unique(test_pred)) > 1:  # Ensure we have at least 2 clusters

            silhouette = silhouette_score(X, test_pred)

            davies_bouldin = davies_bouldin_score(X, test_pred)
            calinski_harabasz = calinski_harabasz_score(X, test_pred)

        if y is not None:
            ari = adjusted_rand_score(y, test_pred)
            nmi = normalized_mutual_info_score(y, test_pred)
            v_measure = v_measure_score(y, test_pred)
            fmi = fowlkes_mallows_score(y, test_pred)
    except Exception as e:
        print(f"Error computing clustering metrics: {e}")

    # Align clusters to ground truth labels using the Hungarian algorithm
    if y is not None:
        try:



            if not multiclass:
                tn, fp, fn, tp = confusion_matrix(y, test_pred).ravel()
                acc = accuracy_score(y, test_pred)
                kappa = cohen_kappa_score(y, test_pred)
                ap = average_precision_score(y, test_pred)

                specificity = tn / (tn + fp) if (tn + fp) > 0 else 0
                sensitivity = tp / (tp + fn) if (tp + fn) > 0 else 0
                fpr = fp / (fp + tn) if (fp + tn) > 0 else 0
                tpr = tp / (tp + fn) if (tp + fn) > 0 else 0
                npv = tn / (tn + fn) if (tn + fn) > 0 else 0
                ppv = tp / (tp + fp) if (tp + fp) > 0 else 0
                f1score = f1_score(y, test_pred)
            else:
                kappa = cohen_kappa_score(y, test_pred)
                specificity = multiclass_specificity(y, test_pred)
                sensitivity = recall_score(y, test_pred, average="macro")
                f1score = f1_score(y, test_pred, average='macro')
                acc = accuracy_score(y, test_pred)
                kappa = cohen_kappa_score(y, test_pred)
                ppv = metrics.precision_score(y, test_pred, average='macro')
                npv = multiclass_npv(y, test_pred)
                noAUC = -1

            # Example predicted labels
            unique, counts = np.unique(test_pred, return_counts=True)
            label_counts = dict(zip(unique, counts))



            # Clustering AUC
            noAUC = -1



        except Exception as e:
            print(f"Error aligning clusters or computing classification metrics: {e}")


    # Jack's Visualization
    printname = ''

    if plot and args.visualize:



        if model_name == "spectralclustering":
            printname = "Spectral Clustering"
        elif model_name == "kmeans":
            printname = "Kmeans"
        elif model_name == "hdbscan":
            printname = "HDBSCAN"
        plot_clusters(S3_CONNECTION, X, test_pred, filename, model_name, True, False,
                      f"{printname} Clustering Visualization")

    if y is not None:
        if not multiclass:
            if testset:
                return sensitivity, specificity, noAUC, acc, ap, kappa, npv, ppv, fpr, tpr, f1score, silhouette, ari, nmi, davies_bouldin, calinski_harabasz, v_measure, fmi
            else:
                return sensitivity, specificity, noAUC, acc, ap, kappa, npv, ppv, f1score
        else:
            if testset:
                all_fpr = np.array([0])
                mean_tpr = np.array([0])

                return sensitivity, specificity, noAUC, acc, ap, kappa, npv, ppv, all_fpr, mean_tpr, f1score, silhouette, ari, nmi, davies_bouldin, calinski_harabasz, v_measure, fmi
            else:
                return sensitivity, specificity, noAUC, acc, ap, kappa, npv, ppv, f1score
    else:
        return silhouette, davies_bouldin, calinski_harabasz




#### WORKING #####
#MICHELLES BRANCH
def getmodelstats(model, X, y, testset, model_name, S3_CONNECTION, filename, args, fullX, fullY, alignedlabels, plot = True):
    print(f"Evaluating model: {model_name} with testset {testset}")
    multiclass = False
    if len(set(y)) > 2: multiclass = True

    # List of clustering models


    # Check if the model is a clustering model
    if model_name in clusteringmodels:
        return clusteringstats(model, fullX, fullY, testset, model_name, S3_CONNECTION, filename, alignedlabels, args, plot)
    else:
        # Handle supervised models (classification)
        test_pred = model.predict(X)
        test_pred_proba = model.predict_proba(X) if hasattr(model, 'predict_proba') else None

        try:
            acc = accuracy_score(y, test_pred)
            kappa = cohen_kappa_score(y, test_pred)
            if not multiclass:
                auc = metrics.roc_auc_score(y, test_pred_proba[:, 1]) if test_pred_proba is not None else 0
                f1score = metrics.f1_score(y, test_pred)
            else:
                auc = metrics.roc_auc_score(y, test_pred_proba, multi_class='ovr')

                f1score = metrics.f1_score(y, test_pred, average="macro")

        except Exception as e:
            print(f"Error computing evaluation metrics: {e}")
            acc = kappa = auc = 0

        try:
            if not multiclass:
                tn, fp, fn, tp = confusion_matrix(y, test_pred).ravel()

                specificity = tn / (tn + fp) if (tn + fp) > 0 else 0
                sensitivity = tp / (tp + fn) if (tp + fn) > 0 else 0
                npv = tn / (tn + fn) if (tn + fn) > 0 else 0
                ppv = tp / (tp + fp) if (tp + fp) > 0 else 0
            else:
                specificity = multiclass_specificity(y, test_pred)
                sensitivity = recall_score(y, test_pred, average="macro")
                ppv = metrics.precision_score(y, test_pred, average='macro')
                npv = multiclass_npv(y, test_pred)

        except Exception as e:
            print(f"Error computing confusion matrix: {e}")
            sensitivity = specificity = npv = ppv = 0

        if not multiclass:

            if testset:
                # Calculate ROC curve
                fpr, tpr, thresholds = metrics.roc_curve(y, test_pred_proba[:, 1])
                roc_auc = metrics.auc(fpr, tpr)
                # Plot the ROC curve
                plt.figure(figsize=(12, 7))
                plt.plot(fpr, tpr, label='ROC curve (area = %0.3f)' % roc_auc)
                plt.plot([0, 1], [0, 1], 'k--')
                plt.xlim([0.0, 1.0])
                plt.ylim([0.0, 1.05])
                plt.xlabel('False Positive Rate')
                plt.ylabel('True Positive Rate')
                plt.title('ROC Curve- ' + model_name)
                plt.legend(loc="lower right")
                buffer = BytesIO()
                plt.savefig(buffer, format='png', bbox_inches='tight')
                buffer.seek(0)
                S3_CONNECTION['client'].put_object(
                    Bucket='classify',
                    Key=quote(filename + '_ROC_' + model_name),
                    Body=buffer.getvalue(),
                    ContentType='image/png'
                )

                plt.close()


            # Return classification metrics
                return sensitivity, specificity, auc, acc, kappa, npv, ppv, fpr, tpr, f1score


            else:
                return sensitivity, specificity, auc, acc, kappa, npv, ppv, f1score
        else:
            if testset:
                # Calculate ROC curve and AUC for each class (OvR)
                fpr = dict()
                tpr = dict()
                roc_auc = dict()
                num_classes = len(test_pred_proba[0])
                y_test_bin = label_binarize(y, classes=np.sort(y.unique()))

                try:
                    for i in range(num_classes):
                        fpr[i], tpr[i], _ = roc_curve(y_test_bin[:, i], test_pred_proba[:, i])
                        roc_auc[i] = metrics.auc(fpr[i], tpr[i])
                    # Compute Macro-average ROC curve
                    all_fpr = np.unique(np.concatenate([fpr[i] for i in range(num_classes)]))
                    mean_tpr = np.zeros_like(all_fpr)

                    for i in range(num_classes):
                        mean_tpr += np.interp(all_fpr, fpr[i], tpr[i])

                    mean_tpr /= num_classes
                except Exception as e:
                    print(f"roc curve: {e}")

                # Plot Macro-average ROC curve
                try:
                    plt.figure(figsize=(12, 7))
                    plt.plot(all_fpr, mean_tpr, label='ROC curve (area = %0.3f)' % auc)
                    plt.plot([0, 1], [0, 1], 'k--')
                    plt.xlim([0.0, 1.0])
                    plt.ylim([0.0, 1.05])
                    plt.xlabel('False Positive Rate')
                    plt.ylabel('True Positive Rate')
                    plt.title('Macro-Average ROC Curve (OvR)- ' + model_name)
                    plt.legend(loc="lower right")
                    buffer = BytesIO()
                    plt.savefig(buffer, format='png', bbox_inches='tight')
                    buffer.seek(0)
                    S3_CONNECTION['client'].put_object(
                        Bucket='classify',
                        Key=filename + '_ROC_' + model_name,
                        Body=buffer.getvalue(),
                        ContentType='image/png'
                    )
                    plt.close()
                except Exception as e:
                    print(f"roc curve: {e}")

                return sensitivity, specificity, auc, acc, kappa, npv, ppv, all_fpr, mean_tpr, f1score
            else:
                return sensitivity, specificity, auc, acc, kappa, npv, ppv, f1score


def objective(trial, emethod, args, X, y, output_f):
    numclasses = len(np.unique(y))
    if emethod == 'randomforest':
        n_estimators = trial.suggest_int('n_estimators', args.n_estimators_start, args.n_estimators_stop, step=args.n_estimators_step)
        max_depth = trial.suggest_int('max_depth', args.max_depth_start, args.max_depth_stop, step=args.max_depth_step)
        min_samples_split = trial.suggest_categorical("min_samples_split", args.min_samples_split)
        min_samples_leaf = trial.suggest_categorical("min_samples_leaf", args.min_samples_leaf)
        bootstrap = trial.suggest_categorical("bootstrap", args.bootstrap)
        criterion = trial.suggest_categorical("criterion", ['gini', 'entropy', 'log_loss'])
        estimator = RandomForestClassifier(random_state=args.random_state, n_estimators=n_estimators,
                                           max_depth=max_depth, min_samples_split=min_samples_split,
                                           bootstrap=bootstrap, min_samples_leaf=min_samples_leaf,
                                           criterion=criterion)

    elif emethod == 'gradientboosting':
        n_estimators = trial.suggest_int('n_estimators', args.n_estimators_start, args.n_estimators_stop, step=args.n_estimators_step)
        subsample = trial.suggest_float('subsample', args.subsample_start, args.subsample_stop, step=args.subsample_step)
        max_features = trial.suggest_float('max_features', args.max_features_start, args.max_features_stop, step=args.max_features_step)
        min_possible_val_fraction = len(np.unique(y)) / len(y)
        validation_fraction = trial.suggest_float('validation_fraction', min(min_possible_val_fraction, args.validation_fraction_start),
                                                  args.validation_fraction_stop, step=args.validation_fraction_step)
        n_iter_no_change = trial.suggest_int('n_iter_no_change', args.n_iter_no_change_start,
                                             args.n_iter_no_change_stop, step=args.n_iter_no_change_step)
        min_samples_split = trial.suggest_categorical("min_samples_split", args.min_samples_split)
        min_samples_leaf = trial.suggest_categorical("min_samples_leaf", args.min_samples_leaf)
        estimator = GradientBoostingClassifier(random_state=args.random_state,
                                               n_estimators=n_estimators, subsample=subsample,
                                               validation_fraction=validation_fraction, max_features=max_features,
                                               min_samples_split=min_samples_split, min_samples_leaf=min_samples_leaf,
                                               n_iter_no_change=n_iter_no_change)
    elif emethod == 'xgboost':
        n_estimators = trial.suggest_int('n_estimators', args.n_estimators_start, args.n_estimators_stop, step=args.n_estimators_step)
        subsample = trial.suggest_float('subsample', args.subsample_start, args.subsample_stop, step=args.subsample_step)
        max_depth = trial.suggest_int('max_depth', args.max_depth_start, args.max_depth_stop, step=args.max_depth_step)
        estimator = XGBClassifier(random_state=args.random_state, n_estimators=n_estimators,  subsample=subsample,
                                  max_depth=max_depth)

    elif emethod == 'histgradientboosting':
        n_iter_no_change = trial.suggest_int('n_iter_no_change', args.n_iter_no_change_start,
                                             args.n_iter_no_change_stop, args.n_iter_no_change_step)
        min_possible_val_fraction = len(np.unique(y)) / len(y)
        validation_fraction = trial.suggest_float('validation_fraction',
                                                  min(min_possible_val_fraction, args.validation_fraction_start),
                                                  args.validation_fraction_stop, step=args.validation_fraction_step)
        learning_rate = trial.suggest_float('learning_rate', args.learning_rate_start, args.learning_rate_stop, step=args.learning_rate_step)
        max_depth = trial.suggest_int('max_depth', args.max_depth_start, args.max_depth_stop, step=args.max_depth_step)
        #min_samples_leaf = trial.suggest_categorical("min_samples_leaf", args.min_samples_leaf)
        class_weight = trial.suggest_categorical('class_weight', ['balanced', None])
        estimator = HistGradientBoostingClassifier(random_state=args.random_state,
                                                   n_iter_no_change=n_iter_no_change,
                                                   validation_fraction=validation_fraction,
                                                   learning_rate=learning_rate, max_depth=max_depth, class_weight=class_weight) #, min_samples_leaf=min_samples_leaf

    elif emethod == 'bagging':
        n_estimators = trial.suggest_int('n_estimators', args.n_estimators_start, args.n_estimators_stop,
                                         step=args.n_estimators_step)
        max_features = trial.suggest_float('max_features', args.max_features_start, args.max_features_stop,
                                           step=args.max_features_step)
        bootstrap = trial.suggest_categorical("bootstrap", args.bootstrap)
        estimator = BalancedBaggingClassifier(random_state=args.random_state, bootstrap=bootstrap,
                                              n_estimators=n_estimators, max_features=max_features)

    elif emethod == 'neuralnetwork':
        hidden_layer_sizes = trial.suggest_int('layer_size', args.nn_hidden_layer_sizes_start,
                                               args.nn_hidden_layer_sizes_stop, step=args.nn_hidden_layer_sizes_step)
        hidden_layer_depth = trial.suggest_int('layer_depth', args.nn_hidden_layer_depth_start,
                                               args.nn_hidden_layer_depth_stop, step=args.nn_hidden_layer_depth_step)

        hidden_layer = tuple(int(hidden_layer_sizes / (4 ** i)) for i in range(hidden_layer_depth))

        solver = trial.suggest_categorical('solver', ['lbfgs', 'adam', 'sgd'])
        alpha = trial.suggest_float('alpha', args.alpha_start, args.alpha_stop, step=args.alpha_step)
        learning_rate_init = trial.suggest_float('learning_rate_init', args.nn_learning_rate_start,
                                                 args.nn_learning_rate_stop, step=args.nn_learning_rate_step)
        learning_rate = trial.suggest_categorical('learning_rate', ['constant', 'invscaling', 'adaptive'])
        estimator = MLPClassifier(max_iter=10000000, random_state=args.random_state, solver=solver, alpha=alpha,
                                  hidden_layer_sizes=hidden_layer, learning_rate_init=learning_rate_init,
                                  learning_rate=learning_rate)

    elif emethod == 'tabpfn':
        # n_estimators = trial.suggest_int('n_estimators', args.n_estimators_start, args.n_estimators_stop, step=args.n_estimators_step)
        estimator = TabPFNClassifier(random_state=args.random_state) #, n_estimators=n_estimators

    elif emethod == 'sgdclassifier':
        loss = trial.suggest_categorical('loss', ['log_loss', 'huber']) #'hinge', 'squared_hinge', (Can't use these because of predict_proba)
        alpha = trial.suggest_float('alpha', args.alpha_start, args.alpha_stop, step=args.alpha_step)
        min_possible_val_fraction = len(np.unique(y)) / len(y)
        validation_fraction = trial.suggest_float('validation_fraction',
                                                  min(min_possible_val_fraction, args.validation_fraction_start),
                                                  args.validation_fraction_stop, step=args.validation_fraction_step)
        n_iter_no_change = trial.suggest_int('n_iter_no_change', args.n_iter_no_change_start,
                                             args.n_iter_no_change_stop, args.n_iter_no_change_step)
        estimator = SGDClassifier(random_state=args.random_state, early_stopping=True, loss=loss, alpha=alpha,
                                  validation_fraction=validation_fraction, n_iter_no_change=n_iter_no_change)

    elif emethod == 'logisticregression':
        solver = trial.suggest_categorical('solver',
                                           ['lbfgs', 'liblinear', 'newton-cg', 'newton-cholesky', 'sag', 'saga'])
        class_weight = trial.suggest_categorical('class_weight', ['balanced', None])
        c = trial.suggest_float('C', args.c_start, args.c_stop, step=args.c_step)
        estimator = LogisticRegression(solver=solver, random_state=args.random_state, class_weight=class_weight, C=c)

    elif emethod == 'kneighbors':
        n_neighbors = trial.suggest_categorical('n_neighbors', [3, 5, 7, 9])
        weights = trial.suggest_categorical('weights', ['uniform', 'distance'])
        min_samples_leaf = trial.suggest_categorical("leaf_size", args.min_samples_leaf)
        p = trial.suggest_categorical('p', [1, 2])
        estimator = KNeighborsClassifier(n_neighbors=n_neighbors, weights=weights, p=p, leaf_size=min_samples_leaf)
    elif emethod == 'spectralclustering':
        affinity_method = trial.suggest_categorical('affinity', ['rbf','nearest_neighbors'])
        eigenvalue_decomposer = trial.suggest_categorical('eigen_solver', ['arpack', 'lobpcg','amg'])
        n_neighbors = trial.suggest_int('n_neighbors', args.nearest_neighbors_start, args.nearest_neighbors_stop,
                                           step=args.nearest_neighbors_step)
        num_components = trial.suggest_int('n_components', args.num_components_start, args.num_components_stop, step = args.num_components_step)
        if args.supervised == False:
            num_clusters = trial.suggest_int('n_clusters', args.num_clusters, args.num_clusters_stop,
                                               step=args.num_clusters_step)
        if args.supervised == True:
            estimator = SpectralClustering(n_clusters=numclasses, affinity=affinity_method, eigen_solver=eigenvalue_decomposer,  n_components=num_components, n_neighbors=n_neighbors)
        else:
            estimator = SpectralClustering(n_clusters=num_clusters, affinity=affinity_method,
                                           eigen_solver=eigenvalue_decomposer, n_components=num_components,
                                           n_neighbors=n_neighbors)



    elif emethod == 'hdbscan':
        min_cluster_size = trial.suggest_int('min_cluster_size', args.min_cluster_size_start, args.min_cluster_size_stop, step=args.min_cluster_size_step)
        min_samples = trial.suggest_int('min_samples', args.min_samples_start, min(max(10, len(X) // 20), args.min_samples_stop), step= args.min_samples_step)
        cluster_selection_epsilon = trial.suggest_float('cluster_selection_epsilon', args.cluster_selection_epsilon_start, args.cluster_selection_epsilon_stop, step =args.cluster_selection_epsilon_step)
        estimator = HDBSCAN(min_cluster_size= min_cluster_size, min_samples=min_samples, cluster_selection_epsilon=cluster_selection_epsilon)


    elif emethod == 'kmeans':
        init_method = trial.suggest_categorical('init', ['k-means++', 'random'])  # Initialization method
        max_iter = trial.suggest_int('max_iter', args.max_iter_start, args.max_iter_stop, step=args.max_iter_step)  # Number of iterations (100-500)
        n_init = trial.suggest_int('n_init', args.n_init_start, args.n_init_stop, step=args.n_init_step)  # Number of initializations (5-20)
        if args.supervised == False:

            num_clusters = trial.suggest_int('n_clusters', args.num_clusters, args.num_clusters_stop,
                                             step=args.num_clusters_step)
        if args.supervised == True:
            estimator = KMeans(n_clusters=numclasses, init=init_method, max_iter=max_iter, n_init=n_init, random_state=args.random_state)
        else:

            estimator = KMeans(n_clusters=num_clusters, init=init_method, max_iter=max_iter, n_init=n_init,
                               random_state=args.random_state)


    # train_X, val_X, train_y, val_y = train_test_split(X, y, random_state=args.random_state, test_size=0.1)
    # estimator.fit(train_X, train_y)
    # test_pred = estimator.predict(val_X)
    # auc = metrics.roc_auc_score(val_y, test_pred)
    if emethod in clusteringmodels:

        best_random = estimator.fit(X)
        score = clusterscoring(best_random, X, y, True, emethod, None, None, False, args, output_f)


    else:
        try:

            score = cross_val_score(estimator, X, y, n_jobs=-1, cv=args.folds, scoring=args.parameter_goal)
        except Exception as e:
            if "The 'scoring' parameter of cross_val_score must be a str among" in str(e):
                log_to_file("Error: Invalid parameter goal for cross validation, using f1 score instead", file=output_f)
                if len(set(y)) > 2:
                    score = cross_val_score(estimator, X, y, n_jobs=-1, cv=args.folds, scoring="f1_macro")
                else:
                    score = cross_val_score(estimator, X, y, n_jobs=-1, cv=args.folds, scoring="f1")
            else:
                log_to_file(f'Error when parameter tuning: {str(e)}', file=output_f)
                score = -1

    try:
        result = score.mean()
    except Exception as e:
        result = score
    return result




###WORKING
def estimatorevaluation(args, emethod, X, y, S3_CONNECTION, output_f, all_columns, filename, mappings, test_X, test_y):
    numclasses = len(set(y))
    results = dict()
    positive_rates = {}
    cancrossvalidate = True
    alignedlabels = None
    multiclass = len(set(y)) > 2
    try:
        train_X = X
        train_y = y
        num_features = len(train_X.columns)

        # define scaler between 0,1
        if args.train_sample_type == 1:
            undersample_train = NearMiss(version=1, n_neighbors=3)
            train_X, train_y = undersample_train.fit_resample(train_X, train_y)

        if args.train_sample_type == 2:
            oversample = RandomOverSampler(random_state=args.random_state)
            train_X, train_y = oversample.fit_resample(train_X, train_y)

        if args.standard_scaler:
            scaler = StandardScaler()
        else:
            scaler = MinMaxScaler(feature_range=(0, 1))

        train_X_indices = train_X.index
        test_X_indices = test_X.index
        # the point of scaling on training data is to prevent "leaking" into the test set
        scaler.fit(train_X.values)

        # scale both sets of data on the train fitted model
        train_X = scaler.transform(train_X.values)
        test_X = scaler.transform(test_X.values)

        # scale entire dataset
        Xs = scaler.transform(X.values)
          # train test merged for clustering
        fullX = np.concatenate((test_X, train_X), axis=0)
        fullY = np.concatenate((test_y, train_y), axis=0)

        positive_rates = {}



        print(f"Tuning enabled: {args.parameter_tune}, Running for {emethod}")
        if args.parameter_tune:
            if emethod in clusteringmodels:
                additional_params = {'emethod': emethod, 'args': args, 'X': fullX, 'y': fullY, 'output_f': output_f}
            else:
                additional_params = {'emethod': emethod, 'args': args, 'X': train_X, 'y': train_y, 'output_f': output_f}
            objective_with_params = partial(objective, **additional_params)
            if args.parameter_goal == 'davies_bouldin_score':
                study = optuna.create_study(direction="minimize",
                                            sampler=optuna.samplers.TPESampler(seed=args.random_state))
            else:
                study = optuna.create_study(direction="maximize",
                                            sampler=optuna.samplers.TPESampler(seed=args.random_state))
            n_trials = args.n_iter
            if emethod == 'tabpfn':  # or emethod == 'bagging' or emethod == 'logisticregression' or emethod == 'sgdclassifier'
                n_trials = 1  # Only do 1 trial for tabpfn cause it takes FOREVER
            try:
                study.optimize(objective_with_params, n_trials=n_trials)  # Begin study
            except Exception as e:
                log_to_file("Error: " + str(e), file=output_f)

                return
            print(f"Best value: {study.best_value}, Best params: {study.best_trial.params}")
            params = study.best_trial.params  # Set best parameters
            best_score = study.best_value
            if emethod == 'randomforest':
                emodel = RandomForestClassifier(random_state=args.random_state, **params)
            elif emethod == 'gradientboosting':
                emodel = GradientBoostingClassifier(random_state=args.random_state, **params)
            elif emethod == 'xgboost':
                emodel = XGBClassifier(random_state=args.random_state, **params)
            elif emethod == 'histgradientboosting':
                emodel = HistGradientBoostingClassifier(random_state=args.random_state, **params)
            elif emethod == 'bagging':
                emodel = BalancedBaggingClassifier(random_state=args.random_state, **params)
            elif emethod == 'neuralnetwork':
                params['hidden_layer_sizes'] = tuple(int(params['layer_size'] / (2 ** i)) for i in range(params['layer_depth']))
                del params['layer_size']
                del params['layer_depth']
                emodel = MLPClassifier(random_state=args.random_state, max_iter=10000000, **params)
            elif emethod == 'tabpfn':
                emodel = TabPFNClassifier(random_state=args.random_state, **params)
            elif emethod == 'sgdclassifier':
                emodel = SGDClassifier(random_state=args.random_state, early_stopping=True, **params)
            elif emethod == 'logisticregression':
                emodel = LogisticRegression(random_state=args.random_state, **params)
            elif emethod == 'kneighbors':
                emodel = KNeighborsClassifier(**params)
            elif emethod == 'spectralclustering':
                emodel = SpectralClustering(random_state=args.random_state, n_clusters=numclasses, **params)
            elif emethod == 'kmeans':
                emodel = KMeans(random_state=args.random_state, n_clusters=numclasses, **params)

            # Fit the random search model
            if emethod not in clusteringmodels:  # this statement only works for supervised models
                best_random = emodel.fit(train_X, train_y)
                test_pred = best_random.predict(test_X)  # Get labels for classification models
                results['labels'] = test_pred.tolist()
            else:
                if emethod in clusteringmodels and emethod != 'hdbscan':     # spectral clustering and kmeans does not work with train test split
                    cancrossvalidate = False
                    best_random = emodel.fit(fullX)
                    test_X, test_y = fullX, fullY
                    train_X, train_y = fullX, fullY
                    alignedlabels = hungarianalgorithm(best_random, fullX, fullY)
                    results['labels'] = alignedlabels.tolist()




        else:  # Don't parameter tune
            if emethod == 'randomforest':
                estimator = RandomForestClassifier(random_state=args.random_state)

            elif emethod == 'xgboost':
                estimator = XGBClassifier(random_state=args.random_state)

            elif emethod == 'gradientboosting':
                estimator = GradientBoostingClassifier(random_state=args.random_state)

            elif emethod == 'histgradientboosting':
                estimator = HistGradientBoostingClassifier(random_state=args.random_state)

            elif emethod == 'bagging':
                estimator = BalancedBaggingClassifier(random_state=args.random_state)

            elif emethod == 'neuralnetwork':
                estimator = MLPClassifier(random_state=args.random_state)

            elif emethod == 'tabpfn':
                estimator = TabPFNClassifier(random_state=args.random_state)

            elif emethod == 'sgdclassifier':
                estimator = SGDClassifier(random_state=args.random_state, loss='log_loss')

            elif emethod == 'logisticregression':
                estimator = LogisticRegression(random_state=args.random_state)

            elif emethod == 'kneighbors':
                estimator = KNeighborsClassifier()
            # clustering models
            elif emethod == 'spectralclustering':
                cancrossvalidate = False
                estimator = SpectralClustering(n_clusters=numclasses, affinity='nearest_neighbors', random_state=args.random_state)

            elif emethod == 'kmeans':
                cancrossvalidate = False
                estimator = KMeans(n_clusters=numclasses, random_state=args.random_state)

            elif emethod == 'hdbscan':
                cancrossvalidate = False

            # Fit the clustering model
            if emethod in clusteringmodels:
                try:
                    best_random = estimator.fit(fullX)
                    best_score = 0

                    # Store labels
                    alignedlabels = hungarianalgorithm(best_random, fullX, fullY)
                    results['labels'] = alignedlabels.tolist()


                except Exception as e:
                    log_to_file(f"Error during clustering with {emethod}: {str(e)}", file=output_f)
                    return

            else:
                try:
                    best_random = estimator.fit(train_X, train_y)
                    best_score = 0
                    test_pred = best_random.predict(test_X)
                    results['labels'] = test_pred.tolist()



                except Exception as e:
                    log_to_file(f"Error during classification with {emethod}: {str(e)}", file=output_f)
                    return

        if othermodels == 0 and hascluster > 0:
            args.shap_feature_explainability = 0

        if args.shap_feature_explainability and not (emethod in clusteringmodels) and emethod != 'tabpfn':
            tree_models = ['randomforest', 'xgboost']
            tree_models_binary_only = ['histgradientboosting', 'gradientboosting']
            linear_models = ['logisticregression', 'sgdclassifier']
            if emethod in tree_models or emethod in linear_models or (emethod in tree_models_binary_only and len(set(y)) == 2):
                ex = shap.Explainer(best_random, train_X)
            else:
                ex = shap.Explainer(best_random.predict_proba, train_X)
            if emethod in tree_models or (emethod in tree_models_binary_only and len(set(y)) == 2):
                shap_all = ex(train_X, check_additivity=False)  # Random forest requires check_additivity to be false (investigate that?)
                shap_test = ex(test_X, check_additivity=False)
            else:
                # if emethod == 'tabpfn':
                #     train_X_new_indices = np.arange(train_X.shape[0])
                #     np.random.seed(args.random_state)
                #     sampled_new_indices = np.sort(np.random.choice(train_X_new_indices, size=min(args.shap_sample_size, len(train_X_new_indices)),
                #                                            replace=False))
                #     sample = train_X[sampled_new_indices]
                #     train_X_indices = train_X_indices[sampled_new_indices]
                #     shap_all = ex(sample)
                #     shap_test = None
                # else:
                shap_all = ex(train_X)
                shap_test = ex(test_X)
            shap_values = shap_all.values
            shap_test_per_row = None

            if len(shap_all.values.shape) == 3:  # If we have three dimensions of SHAP
                averaged_rows = [[sum(np.absolute(items)) / len(items) for items in row] for row in shap_values]
                transposed_rows = list(zip(*averaged_rows))
                shap_values = [sum(column) / len(column) for column in transposed_rows]
                if len(set(y)) == 2:
                    shap_per_row = shap_all.values[:, :, 1]
                    if shap_test is not None:
                        shap_test_per_row = shap_test.values[:, :, 1]
                else:
                    shap_per_row = shap_all.values
                    if shap_test is not None:
                        shap_test_per_row = shap_test.values
            else:
                shap_values = np.mean(np.absolute(shap_values), axis=0)
                shap_per_row = shap_all.values
                if shap_test is not None:
                    shap_test_per_row = shap_test.values

            shap_all.feature_names = X.columns.tolist()
            if len(set(y)) > 2:
                if mappings is None:
                    new_columns = [f'{feature_name}_class_{class_name}' for feature_name in shap_all.feature_names for class_name in best_random.classes_]
                else:
                    mapped_classes = pd.Series(best_random.classes_).map(mappings).to_numpy()
                    new_columns = [f'{feature_name}_class_{class_name}' for feature_name in shap_all.feature_names for class_name in mapped_classes]
                shap_per_row = shap_per_row.reshape(shap_per_row.shape[0], shap_per_row.shape[1] * shap_per_row.shape[2])
                shap_per_row_df = pd.DataFrame(shap_per_row, columns=new_columns)
            else:
                shap_per_row_df = pd.DataFrame(shap_per_row, columns=shap_all.feature_names)
            shap_per_row_df = shap_per_row_df.round(4)
            shap_per_row_df.index = train_X_indices
            shap_per_row_df.index.name = 'Row Number'
            shap_per_row_df['dataset'] = 'train'
            shap_per_row_df = pd.merge(shap_per_row_df, train_y, left_index=True, right_index=True, how='left')
            if shap_test_per_row is not None:
                if len(set(y)) > 2:
                    shap_test_per_row = shap_test_per_row.reshape(shap_test_per_row.shape[0], shap_test_per_row.shape[1] * shap_test_per_row.shape[2])
                    shap_test_per_row_df = pd.DataFrame(shap_test_per_row, columns=new_columns)
                else:
                    shap_test_per_row_df = pd.DataFrame(shap_test_per_row, columns=shap_all.feature_names)
                shap_test_per_row_df = shap_test_per_row_df.round(4)
                shap_test_per_row_df.index = test_X_indices
                shap_test_per_row_df = pd.merge(shap_test_per_row_df, test_y, left_index=True, right_index=True, how='left')
                shap_test_per_row_df['predicted_'+args.class_column] = test_pred
                shap_test_per_row_df['dataset'] = 'test'
                shap_per_row_df = pd.concat([shap_per_row_df, shap_test_per_row_df])
                new_column_order = ['dataset'] + [col for col in shap_per_row_df.columns if col != 'dataset']
                shap_per_row_df = shap_per_row_df[new_column_order]
                shap_per_row_df.index.name = 'Row Number'

                shap_per_row_df = shap_per_row_df.sort_values(by=[shap_per_row_df.index.name, 'dataset'], ascending=[True, False])
            else:
                shap_per_row_df['predicted_' + args.class_column] = pd.NA
                shap_per_row_df = shap_per_row_df.sort_index()
            if mappings is not None:
                shap_per_row_df[args.class_column] = shap_per_row_df[args.class_column].map(mappings)
                shap_per_row_df['predicted_'+args.class_column] = shap_per_row_df['predicted_'+args.class_column].map(mappings)
            shap_row_buffer = StringIO()
            shap_per_row_df.to_csv(shap_row_buffer)
            response = S3_CONNECTION['client'].put_object(Body=shap_row_buffer.getvalue(), Bucket='classify',
                                                          Key=quote(filename + '_shap_rows_' + emethod))
            plt.cla()
            plt.clf()

            if len(set(y)) > 2:
                for class_idx in range(shap_all.values.shape[2]):
                    if mappings is None:
                        class_idx_label = class_idx
                    else:
                        class_idx_label = mappings[class_idx]
                    shap_all.feature_names = X.columns.tolist()
                    shap.plots.beeswarm(shap_all[:, :, class_idx], show=False, max_display=args.shap_diagram_features)  # Select SHAP values for class i
                    plt.title(f"SHAP Beeswarm Plot for {emethod}- Class {class_idx_label}")

                    ax = plt.gca()
                    xlim = ax.get_xlim()
                    y_pos_text = -1.9
                    ax.xaxis.labelpad = 25

                    # Define the text for the legend with Unicode arrows
                    positive_text = f"Influences model to predict '{class_idx_label}' \u2192"  # Right arrow
                    negative_text = f"\u2190 Influences model to not predict '{class_idx_label}'"  # Left arrow

                    # Place negative influence text on the left
                    ax.text(xlim[0], y_pos_text - 0.4, negative_text, ha='left', va='center', fontsize=10, color='#444444')

                    # Place positive influence text on the right
                    ax.text(xlim[1], y_pos_text, positive_text, ha='right', va='center', fontsize=10, color='#444444')

                    buffer = BytesIO()
                    plt.savefig(buffer, format='png', bbox_inches='tight')
                    buffer.seek(0)
                    S3_CONNECTION['client'].put_object(
                        Bucket='classify',
                        Key=quote(filename + '_SHAP_' + emethod + f"{class_idx_label}"),
                        Body=buffer.getvalue(),
                        ContentType='image/png'
                    )
                    plt.cla()
                    plt.clf()
                    plt.close()
            else:
                if len(shap_all.values.shape) == 3 and len(set(y)) == 2:
                    shap_all = shap_all[:, :, 1]

                shap.plots.beeswarm(shap_all, show=False,
                                    max_display=args.shap_diagram_features)  # Create beeswarm plot
                ax = plt.gca()
                xlim = ax.get_xlim()
                y_pos_text = -1.9
                ax.xaxis.labelpad = 25

                # Define the text for the legend with Unicode arrows
                if mappings is not None:
                    positive_text = f"Influences model to predict '{mappings[1]}' \u2192"  # Right arrow
                    negative_text = f"\u2190 Influences model to predict '{mappings[0]}'"  # Left arrow
                else:
                    positive_text = "Influences model to predict '1' \u2192"  # Right arrow
                    negative_text = "\u2190 Influences model to predict '0'"  # Left arrow

                # Place negative influence text on the left
                ax.text(xlim[0], y_pos_text - 0.4, negative_text, ha='left', va='center', fontsize=10, color='#444444')

                # Place positive influence text on the right
                ax.text(xlim[1], y_pos_text, positive_text, ha='right', va='center', fontsize=10, color='#444444')
                plt.title(emethod)
                buffer = BytesIO()
                plt.savefig(buffer, format='png', bbox_inches='tight')
                buffer.seek(0)
                S3_CONNECTION['client'].put_object(
                    Bucket='classify',
                    Key=quote(filename + '_SHAP_' + emethod),

                    Body=buffer.getvalue(),
                    ContentType='image/png'
                )
                plt.close()
            total = sum(shap_values)  # These two lines convert shap values to percentages for easier comparison between models
            if total != 0:
                shap_values = [float(i) / total for i in shap_values]
            else:
                shap_values = [0] * len(shap_values)

            columns = X.columns.tolist()
            columns_not_present = [item for item in all_columns if item not in columns]

            shap_dict = dict(zip(columns, [abs(item) for item in shap_values]))
            shap_dict = {k: v for k, v in sorted(shap_dict.items(), key=lambda item: item[1], reverse=True)}
            for column in columns_not_present:
                shap_dict[column] = -1
            shap_importance_json = json.dumps(shap_dict)
        if emethod in clusteringmodels:
            if args.shap_feature_explainability:
                log_to_file('SHAP not supported for clustering models', file=output_f)
            shap_dict = {key: -1 for key in all_columns}
            shap_importance_json = json.dumps(shap_dict)
        if emethod == 'tabpfn' and args.shap_feature_explainability:
            log_to_file('SHAP not supported for TabPFN model', file=output_f)
            shap_dict = {key: -1 for key in all_columns}
            shap_importance_json = json.dumps(shap_dict)

        # Calculate odds ratio for logistic regression
        if emethod == 'logisticregression':
            log_odds = best_random.coef_[0]
            odds_ratios = np.exp(log_odds)
            odds_ratios_df = pd.DataFrame({'Feature': all_columns, 'Odds Ratio': odds_ratios})

            #Get CI for odds ratio
            float_X = X.astype(float)
            se = np.sqrt(np.diag(np.linalg.inv(np.dot(float_X.T, float_X)) * best_random.coef_.var()))

            # Compute 95% confidence intervals
            z = 1.96  # For 95% confidence level
            lower_ci = np.exp(log_odds - z * se)
            upper_ci = np.exp(log_odds + z * se)

            # Add to DataFrame
            odds_ratios_df["95% CI Lower"] = lower_ci
            odds_ratios_df["95% CI Upper"] = upper_ci
            odds_ratios_df.sort_values(by=['Odds Ratio'], ascending=False, inplace=True)
            dataset_buffer = StringIO()
            odds_ratios_df.to_csv(dataset_buffer, index=False)
            response = S3_CONNECTION['client'].put_object(Body=dataset_buffer.getvalue(), Bucket='classify',
                                                          Key=quote(filename + '_logisticregression_odds_ratio'))
        # if model save is enabled
        if not args.disable_model_save:
            print("Saving best model:")

            model = emethod + '_model.joblib'
            buffer = BytesIO()
            dump(best_random, buffer)
            if buffer.tell() == 0:
                log_to_file(f'Saving {emethod} model joblib file failed: filesize 0', file=output_f)
            elif buffer.tell() >= 1024*1024*1024: #One GB
                log_to_file(f'Saving {emethod} model joblib file failed: file size is larger than 1 GB', file=output_f)
            else:
                buffer.seek(0)
                try:
                    S3_CONNECTION['client'].put_object(
                        Bucket='classify',
                        Key=quote(filename+'_'+model),
                        Body=buffer.getvalue()
                    )
                except Exception as e:
                    log_to_file(f'Saving {emethod} model joblib file failed: {str(e)}', file=output_f)

            buffer = BytesIO()
            dump(scaler, buffer)
            buffer.seek(0)
            S3_CONNECTION['client'].put_object(
                Bucket='classify',
                Key=quote(filename + '_scaler.joblib'),
                Body=buffer.getvalue()
            )

            # dump(best_random, model)
            # dump(scaler, 'scaler.joblib')
            # task.upload_artifact(model, artifact_object=model)
            # task.upload_artifact('scaler.joblib', artifact_object='scaler.joblib')

            # Get test set predictions & metrics
            print("Calculating prediction across test set")
            try:
                test_results = getmodelstats(best_random, test_X, test_y, True, emethod, S3_CONNECTION, filename, args,
                                             fullX, fullY, alignedlabels)



                # this can stay the same
                if emethod in clusteringmodels:
                    (test_sensitivity, test_specificity, test_auc, test_acc, test_ap, test_kappa,
                     test_npv, test_ppv, fpr, tpr, test_f1score, silhouette, ari, nmi, davies_bouldin,
                     calinski_harabasz, v_measure, fmi) = test_results



                else:
                    silhouette = ari = nmi = davies_bouldin = calinski_harabasz = v_measure = fmi = -1
                    (test_sensitivity, test_specificity, test_auc, test_acc, test_kappa, test_npv, test_ppv,
                     fpr, tpr, test_f1score) = test_results

                positive_rates[emethod] = {'tpr': tpr.tolist(), 'fpr': fpr.tolist()}


            except Exception as e:
                if "Expected 2D array, got 1D array instead:" in str(e):
                    log_to_file(
                        "Shape of data is not expected. Ensure you are using the 'multiclass' option if performing multiclassification.",
                        file=output_f)
                else:
                    log_to_file("Error in testset prediction: " + str(e), file=output_f)
                test_sensitivity = test_specificity = test_auc = test_acc = test_kappa = test_npv = test_f1score = test_ppv = -1

            # Cross-validation predictions
            print("Calculating cross validated prediction across entire data set")
            try:
                if cancrossvalidate:
                    cvt_results = do_cross_validate(Xs, y, best_random, args.folds, args.repeats)
                    (cvt_sensitivity, cvt_sensitivity_moe, cvt_specificity, cvt_specificity_moe, cvt_auc, cvt_auc_moe,
                     cvt_acc, cvt_acc_moe,
                     cvt_ppv, cvt_ppv_moe, cvt_npv, cvt_npv_moe, cvt_f1score, cvt_f1score_moe) = cvt_results
                else:
                    cvt_sensitivity = cvt_f1score = cvt_f1score_moe = cvt_specificity = cvt_auc = cvt_acc = cvt_ppv = cvt_npv = cvt_sensitivity_moe = cvt_specificity_moe = cvt_auc_moe = cvt_acc_moe = cvt_ppv_moe = cvt_npv_moe = -1
            except Exception as e:
                if "Expected 2D array, got 1D array instead:" in str(e):
                    log_to_file(
                        "Shape of data is not expected. Ensure you are using the 'multiclass' option if performing multiclassification.",
                        file=output_f)
                else:
                    log_to_file("Error cross validation: " + str(e), file=output_f)
                cvt_sensitivity = cvt_f1score = cvt_f1score_moe = cvt_specificity = cvt_auc = cvt_acc = cvt_ppv = cvt_npv = cvt_sensitivity_moe = cvt_specificity_moe = cvt_auc_moe = cvt_acc_moe = cvt_ppv_moe = cvt_npv_moe = -1

            # Get training set predictions & metrics

            print("Calculating prediction across entire training set")
            if emethod not in clusteringmodels:
                try:
                    train_results = getmodelstats(best_random, train_X, train_y, False, emethod, S3_CONNECTION, filename,
                                                  args, fullX, fullY, alignedlabels)
                    (trt_sensitivity, trt_specificity, trt_auc, trt_acc, trt_kappa, trt_npv,
                     trt_ppv, trt_f1score) = train_results

                except Exception as e:
                    if "Expected 2D array, got 1D array instead:" in str(e):
                        log_to_file(
                            "Shape of data is not expected. Ensure you are using the 'multiclass' option if performing multiclassification.",
                            file=output_f)
                    else:
                        log_to_file("Error in trainset prediciton: " + str(e), file=output_f)
                    trt_sensitivity = trt_specificity = trt_auc = trt_acc = trt_kappa = trt_f1score = trt_npv = trt_ppv = -1
            else:
                trt_sensitivity = trt_specificity = trt_auc = trt_acc = trt_kappa = trt_f1score = trt_npv = trt_ppv = -1

            # Store results

            if hascluster == 0:
                results.update({
                    'test_auc': test_auc, 'test_acc': test_acc, 'test_sensitivity': test_sensitivity,
                    'test_specificity': test_specificity, 'test_npv': test_npv, 'test_ppv': test_ppv,
                    'test_f1score': test_f1score, 'test_kappa': test_kappa,
                    'trt_auc': trt_auc, 'trt_acc': trt_acc, 'trt_sensitivity': trt_sensitivity,
                    'trt_specificity': trt_specificity, 'trt_npv': trt_npv, 'trt_ppv': trt_ppv,
                    'trt_f1score': trt_f1score, 'trt_kappa': trt_kappa,
                    'best_score': best_score, 'n_train': train_X.shape[0], 'n_test': test_X.shape[0],
                    'cvt_auc': str(cvt_auc) + f" ± {cvt_auc_moe}", 'cvt_acc': str(cvt_acc) + f" ± {cvt_acc_moe}",
                    'cvt_sensitivity': str(cvt_sensitivity) + f" ± {cvt_sensitivity_moe}",
                    'cvt_specificity': str(cvt_specificity) + f" ± {cvt_specificity_moe}",
                    'cvt_ppv': str(cvt_ppv) + f" ± {cvt_ppv_moe}",
                    'cvt_npv': str(cvt_npv) + f" ± {cvt_npv_moe}",
                    'cvt_f1score': str(cvt_f1score) + f" ± {cvt_f1score_moe}",
                })
            elif othermodels == 0 and hascluster > 0:
                results.update({
                    'test_auc': test_auc, 'test_acc': test_acc, 'test_sensitivity': test_sensitivity,
                    'test_specificity': test_specificity, 'test_npv': test_npv, 'test_ppv': test_ppv,
                    'test_f1score': test_f1score, 'test_kappa': test_kappa,
                    'trt_auc': trt_auc, 'trt_acc': trt_acc, 'trt_sensitivity': trt_sensitivity,
                    'trt_specificity': trt_specificity, 'trt_npv': trt_npv, 'trt_ppv': trt_ppv,
                    'trt_f1score': trt_f1score, 'trt_kappa': trt_kappa,
                    'best_score': best_score, 'n_train': train_X.shape[0], 'n_test': test_X.shape[0],
                    'silhouette_score': silhouette, 'adjusted_rand_index': ari, 'normalized_mutual_info': nmi,
                    'davies_bouldin_index': davies_bouldin, 'calinski_harabasz_index': calinski_harabasz,
                    'v_measure': v_measure, 'fowlkes_mallows_index': fmi
                })
            else:
                results.update({
                    'test_auc': test_auc, 'test_acc': test_acc, 'test_sensitivity': test_sensitivity,
                    'test_specificity': test_specificity, 'test_npv': test_npv, 'test_ppv': test_ppv,
                    'test_f1score': test_f1score, 'test_kappa': test_kappa,
                    'trt_auc': trt_auc, 'trt_acc': trt_acc, 'trt_sensitivity': trt_sensitivity,
                    'trt_specificity': trt_specificity, 'trt_npv': trt_npv, 'trt_ppv': trt_ppv,
                    'trt_f1score': trt_f1score, 'trt_kappa': trt_kappa,
                    'best_score': best_score, 'n_train': train_X.shape[0], 'n_test': test_X.shape[0],
                    'cvt_auc': str(cvt_auc) + f" ± {cvt_auc_moe}", 'cvt_acc': str(cvt_acc) + f" ± {cvt_acc_moe}",
                    'cvt_sensitivity': str(cvt_sensitivity) + f" ± {cvt_sensitivity_moe}",
                    'cvt_specificity': str(cvt_specificity) + f" ± {cvt_specificity_moe}",
                    'cvt_ppv': str(cvt_ppv) + f" ± {cvt_ppv_moe}",
                    'cvt_npv': str(cvt_npv) + f" ± {cvt_npv_moe}",
                    'cvt_f1score': str(cvt_f1score) + f" ± {cvt_f1score_moe}",
                    'silhouette_score': silhouette, 'adjusted_rand_index': ari, 'normalized_mutual_info': nmi,
                    'davies_bouldin_index': davies_bouldin, 'calinski_harabasz_index': calinski_harabasz,
                    'v_measure': v_measure, 'fowlkes_mallows_index': fmi
                })


            if args.shap_feature_explainability:
                for key, value in json.loads(shap_importance_json).items():
                    results['shap_' + key] = value


    except Exception as e:
        exc_type, exc_obj, tb = sys.exc_info()
        lineno = tb.tb_lineno
        log_to_file(f"Error in training and evaluation on line {lineno}: {e}", file=output_f)
        traceback.print_exc()

        results.update({key: -1 for key in results})

        # print(f"labels: {results['labels']}")

    return results, positive_rates


def write_report(args, model_results, S3_CONNECTION, filename_key, positive_rates):
    models_to_skip = []
    for model in model_results:
        if model['results']['best_score'] == -1:
            models_to_skip.append(model['model'])
        if not args['parameter_tune']:
            del model['results']['best_score'] #Remove best_score from keys if no parameter tuning
    results_list = [key for key in model_results[0]['results'].keys() if key != 'labels']
    header = 'model,features,' + ','.join(results_list)

    labels = model_results[0]['results']['labels']

    multiclass = False
    if len(set(labels)) > 2:
        multiclass = True
    columns = header.split(',')
    df = pd.DataFrame(columns=columns)

    for model_stats in model_results:
        column_key = model_stats['column_key']

        count = 0
        if model_stats['model'] in models_to_skip:
            continue
        # if model_stats['results'][list(model_stats['results'].keys())[-1]] == -1:  # Skip rows with only -1s (not sure if its necessary and don't know which field to check)
        #     continue

        for results_name in results_list:
            model_name = model_stats['model']
            if count == 0:
                line = model_name + ',' + column_key
            if results_name != 'labels':
                if results_name[:3] != 'cvt':
                    result = str(round(model_stats['results'][results_name], 3))
                else:
                    if model_stats['results'][results_name][:3] == "-1":
                        result = "-1 ± -1"
                    else:
                        words = model_stats['results'][results_name].split(" ")
                        roundpart1 = str(round(float(words[0]), 3))
                        plusminus = words[1]
                        roundpart2 = str(round(float(words[2]), 3))
                        result = roundpart1 + " " + plusminus + " " + roundpart2
            else:
                result = str((model_stats['results'][results_name])).replace(',', '')
            if result == "-1" or result[:2] == "-1":
                result = "N/A"
            line = line + ',' + result
            count += 1
        row = line.split(',')
        df = pd.concat([df, pd.DataFrame([row], columns=df.columns)], ignore_index=True)


    dataset_buffer = StringIO()
    df.to_csv(dataset_buffer, index=False)
    response = S3_CONNECTION['client'].put_object(Body=dataset_buffer.getvalue(), Bucket='classify',
                                                  Key=quote(filename_key + '_results'))

    if othermodels == 0 and hascluster > 0:
        df['cvt_auc'] = "N/A"
        df['cvt_acc'] = "N/A"
        df['cvt_precision'] = "N/A"
        df['cvt_recall'] = "N/A"

    # task.upload_artifact('results', artifact_object=df)


    if args.visualize:
        if not args.supervised:
            labelfile(model_results,S3_CONNECTION, filename_key)
        visualize(df, S3_CONNECTION, filename_key, args, positive_rates, multiclass)





def labelfile(modelresults, S3_CONNECTION, filename):


    # Create a copy of X with row indices
    result_df = pd.DataFrame()

    result_df.rename(columns={"index": "row_index"}, inplace=True)


    # Add labels from each model
    for result in modelresults:
        model_name = result['model']
        labels = result['results'].get('labels', None)

        if labels is not None:
            col_name = f"{model_name} labels"
            result_df[col_name] = labels
        else:
            print(f"Warning: No labels found for model '{model_name}'.")

    # Print full DataFrame


    # Save to CSV locally
    local_filename = f"{filename}_labeled.csv"
    resultcsv = result_df.to_csv

    result_df.reset_index(inplace=True)

    csv_buffer = BytesIO()

    result_df.to_csv(csv_buffer, index=False)
    csv_buffer.seek(0)  # Move back to the start of the buffer


    # Upload to S3
    S3_CONNECTION['client'].put_object(
        Bucket='classify',
        Key=quote(filename + '_labeled'),
        Body=csv_buffer.getvalue(),
        ContentType='text/csv'
    )





def visualize(data, S3_CONNECTION, filename_key, args, positive_rates, multiclass):
    columns_to_skip = ['model', 'features']
    for col in data.columns:
        if col[:3] == "cvt":
            columns_to_skip.append(col)

    columns_to_convert = [col for col in data.columns if col not in columns_to_skip]
    data[columns_to_convert] = data[columns_to_convert].apply(pd.to_numeric, errors='coerce') #here
    data['features_used'] = data['features'].astype('object')
    data['features_used'] = data['features_used'].str.split('[', n=1).str[-1]  # Get list of features used, parsed from metric column
    data['features_used'] = data['features_used'].str[:-1]
    data['features_used'] = data['features_used'].str.split('-')

    if args.supervised:
        trueFalseRates(data, S3_CONNECTION, filename_key)
        if not multiclass:
            modelMetricHeatmap(data, S3_CONNECTION, filename_key, True)

        else:
            modelMetricHeatmapMulticlass(data, S3_CONNECTION, filename_key)

        if othermodels != 0:
            if multiclass:
                newbars(data, S3_CONNECTION, filename_key, True)
            else:
                newbars(data, S3_CONNECTION, filename_key, False)



            if args.parameter_tune:
                bestScore(data, S3_CONNECTION, filename_key)
            if (len(data[data['test_auc'].notnull()])) >= 2:
                createROC(positive_rates, S3_CONNECTION, filename_key, clusteringmodels)
    else:
        modelMetricHeatmap(data, S3_CONNECTION, filename_key, False)



def trainer_func(args, S3_CONNECTION, full_dataset, testset, output_f, server, filename_key, task_id, api_key):
    global hascluster
    global othermodels
    global clusteringmodels
    clusteringmodels = {'spectralclustering': 1, 'kmeans': 1, 'hdbscan': 1}
    (hascluster, othermodels) = hasclustermodel(args)

    # 0. If there are any string columns left, that means it must be the class column because of pre-processing, so we know we have mappings
    class_string_mapped = (full_dataset.dtypes == 'object').any()
    if class_string_mapped:
        df_mappings = full_dataset[[args.class_column, args.class_column+'_mapping']].drop_duplicates()
        mappings = df_mappings.set_index(args.class_column)[args.class_column+'_mapping'].to_dict()
        full_dataset = full_dataset.drop([args.class_column+'_mapping'], axis=1)
        if testset is not None:
            testset = testset.drop([args.class_column+'_mapping'], axis=1) #Drop this column from testset if separate testset was uploaded
    else:
        mappings = None

    # 1. SPLIT INTO TRAINING AND TEST SET, OR READ IN SEPARATE TESTSET
    log_to_file('model training list: ' + str(args.train_group), file=output_f)
    if testset is not None:  # Read in separate test set if necessary
        test_dataset = testset
        train_dataset = full_dataset
    else:  # If no separate testset, create one from the full dataset
        train_dataset, test_dataset = train_test_split(full_dataset, test_size=args.test_size,
                                                       stratify=full_dataset[args.class_column], random_state=args.random_state)

    # 2. CHECK IF ANY MISSING VALUES MADE IT THROUGH COLUMN SELECTION PAGE. IF SO, DROP THOSE ROWS
    missing_train = train_dataset.isna().any().any()
    missing_test = test_dataset.isna().any().any()
    if missing_train:
        log_to_file('Dropping training set rows with missing values. Handle missing values on dataset upload page.', file=output_f)
        train_dataset = train_dataset.dropna()
    if missing_test:
        log_to_file('Dropping testset rows with missing values. Handle missing values on dataset upload page.',
                    file=output_f)
        test_dataset = test_dataset.dropna()

    #Encode for multiclass to ensure all models work
    train_dataset[args.class_column] = LabelEncoder().fit_transform(train_dataset[args.class_column])
    test_dataset[args.class_column] = LabelEncoder().fit_transform(test_dataset[args.class_column])

    # 3. IF WE WANT TO GENERATE SYNTHETIC DATA, REPLACE TRAINING SET WITH SYNTHETIC
    if args.synthesize_original or args.synthesize_new:  # Generate new data
        try:
            train_dataset = build_dataset(args, train_dataset, S3_CONNECTION, filename_key)
        except Exception as e:
            log_to_file("Error: "+ str(e), file=output_f)
            return

    all_columns = train_dataset.columns.tolist()
    all_columns.remove(args.class_column)

    model_results = []

    best_score = 0.0

    model_itteration = 0

    # 4. SET DATASETS AND COLUMNS
    log_to_file('Starting Training', file=output_f)
    # each one of these is a dataset, create X and y in each itteration
    X = train_dataset[all_columns]
    y = train_dataset[args.class_column]

    try:
        test_y = test_dataset[args.class_column]
    except Exception as e:
        log_to_file("No class column in test set", file=output_f)
        return
    try:
        test_X = test_dataset[all_columns]
    except Exception as e:
        log_to_file("Columns in train and test sets do not match", file=output_f)
        return

    log_to_file('Current column_list: ' + str(all_columns), file=output_f)

    # 5. LOOP THROUGH EACH SELECTED MODEL TO TRAIN AND EVALUATE
    overall_positive_rates = {}

    for i, model in enumerate(args.train_group):

        if model == 'tabpfn' and len(all_columns) > 100:
            log_to_file('Skipping TabPFN model, as it only supports up to 100 features', file=output_f)
        else:
            log_to_file('evaluating model: ' + model, file=output_f)
            column_key = str(all_columns).replace(',', '-').replace('\'', '').replace(' ', '')
            try:
                results, positive_rates = estimatorevaluation(args, model, X, y, S3_CONNECTION, output_f, all_columns,
                                              filename_key, mappings, test_X=test_X,
                                              test_y=test_y) #Function to train model and get results
                overall_positive_rates = overall_positive_rates | positive_rates
                update = {'completed':i+1, 'total':len(args.train_group), 'report_uuid':args.report_uuid}
                response = requests.post(server+'/update_training', data=update, headers={'Authorization': f'Bearer {api_key}', 'Accept': 'application/json'})
                if results is None or len(results) == 0:  # Results is only None if something broke, so we want to move on to next model
                    continue
                model_stats = dict()
                model_stats['model'] = model
                model_stats['column_key'] = column_key
                model_stats['results'] = results
                model_best_score = results['best_score']
                if best_score < model_best_score:
                    log_to_file("model improved: previous_best=" + str(best_score) + " current_best=" + str(model_best_score),
                          file=output_f)
                    best_score = model_best_score

                model_results.append(model_stats)



                with open(args['file_prefix']+'positive_rates_' + task_id + '.json', 'w') as f:
                    json.dump(overall_positive_rates, f)
                with open(args['file_prefix']+'model_results_' + task_id + '.json', 'w') as f:
                    json.dump(model_results, f)
            except Exception as e:
                log_to_file("Error in train/evaluation: " + str(e), file=output_f)

    model_itteration += 1

    # 6. CREATE FINAL REPORT WITH MODEL RESULTS
    try:
        if len(model_results) == 0:
            log_to_file("Could not write report; no model results found.", file=output_f)
            return
        write_report(args, model_results, S3_CONNECTION, filename_key, overall_positive_rates)
    except Exception as e:
        log_to_file("Error in writing report: " + str(e), file=output_f)
        return



def trainer(args, S3_CONNECTION, full_dataset, testset, server, filename, task_id, api_key):
    output_f_name = args['file_prefix']+'output_'+task_id+'.txt'
    if args.supervised == True:
        trainer_func(args, S3_CONNECTION, full_dataset, testset, output_f_name, server, filename, task_id, api_key)
    else:
        uns_trainer_func(args, S3_CONNECTION, full_dataset, testset, output_f_name, server, filename, task_id, api_key)

    #task.upload_artifact('output log', artifact_object=output_f_name)
    #response = S3Transfer(S3_CONNECTION['client'], S3_CONNECTION['config']).upload_file(output_f_name, 'classify', filename+'_output_log')


def uns_trainer_func(args, S3_CONNECTION, full_dataset, testset, output_f, server, filename_key, task_id, api_key):
    global hascluster
    global othermodels
    global clusteringmodels
    clusteringmodels = dict()
    clusteringmodels = {'spectralclustering': 1, 'kmeans': 1, 'hdbscan': 1}
    (hascluster, othermodels) = hasclustermodel(args)

    # 1. SPLIT INTO TRAINING AND TEST SET, OR READ IN SEPARATE TESTSET
    log_to_file('model training list: ' + str(args.train_group), file=output_f)

    train_dataset = full_dataset


    # 2. CHECK IF ANY MISSING VALUES MADE IT THROUGH COLUMN SELECTION PAGE. IF SO, DROP THOSE ROWS
    missing_train = train_dataset.isna().any().any()
    if missing_train:
        log_to_file('Dropping rows with missing values. Handle missing values on dataset upload page.',
                    file=output_f)
        train_dataset = train_dataset.dropna()




    all_columns = train_dataset.columns.tolist()
    try:
        all_columns.remove(args.class_column)
    except Exception as e:
        log_to_file(f'{e}',
                    file=output_f)


    model_results = []

    best_score = 0.0

    model_itteration = 0

    # 4. SET DATASETS AND COLUMNS
    log_to_file('Starting Training', file=output_f)
    # each one of these is a dataset, create X and y in each itteration
    X = train_dataset[all_columns]




    log_to_file('Current column_list: ' + str(all_columns), file=output_f)

    # 5. LOOP THROUGH EACH SELECTED MODEL TO TRAIN AND EVALUATE
    overall_positive_rates = {}

    for i, model in enumerate(args.train_group):



        log_to_file('evaluating model: ' + model, file=output_f)
        column_key = str(all_columns).replace(',', '-').replace('\'', '').replace(' ', '')
        try:
            results = uns_estimatorevaluation(args, model, X, S3_CONNECTION, output_f, all_columns,
                                                          filename_key)  # Function to train model and get results

            update = {'completed': i + 1, 'total': len(args.train_group), 'report_uuid':args.report_uuid}
            response = requests.post(server + '/update_training', data=update, headers={'Authorization': f'Bearer {api_key}', 'Accept': 'application/json'})
            if results is None or len(results) == 0:  # Results is only None if something broke, so we want to move on to next model
                continue
            model_stats = dict()
            model_stats['dataset'] = str(args.dataset_path)
            model_stats['model'] = model
            model_stats['column_key'] = column_key
            model_stats['results'] = results
            model_best_score = results['best_score']
            if best_score < model_best_score:
                log_to_file(
                    "model improved: previous_best=" + str(best_score) + " current_best=" + str(model_best_score),
                    file=output_f)
                best_score = model_best_score

            model_results.append(model_stats)

            with open(args['file_prefix'] + 'model_results_' + task_id + '.json', 'w') as f:
                json.dump(model_results, f)
        except Exception as e:
            log_to_file("Error in train/evaluation: " + str(e), file=output_f)

    model_itteration += 1

    # 6. CREATE FINAL REPORT WITH MODEL RESULTS
    try:
        if len(model_results) == 0:
            log_to_file("Could not write report; no model results found.", file=output_f)
            return
        write_report(args, model_results, S3_CONNECTION, filename_key, overall_positive_rates)
    except Exception as e:
        log_to_file("Error in writing report: " + str(e), file=output_f)
        return


def uns_estimatorevaluation(args, emethod, X, S3_CONNECTION, output_f, all_columns, filename):
    results = dict()
    clusteringmodels = dict()
    clusteringmodels = {'spectralclustering': 1, 'kmeans': 1, 'hdbscan': 1}

    try:
        num_features = len(X.columns)

        if args.standard_scaler:
            scaler = StandardScaler()
        else:
            scaler = MinMaxScaler(feature_range=(0, 1))

        scaler.fit(X.values)
        X = scaler.transform(X.values)


        print(f"Tuning enabled: {args.parameter_tune}, Running for {emethod}")
        if args.parameter_tune:
            additional_params = {'emethod': emethod, 'args': args, 'X': X, 'y': None, 'output_f':  output_f}
            objective_with_params = partial(objective, **additional_params)
            if args.parameter_goal == 'davies_bouldin_score':
                study = optuna.create_study(direction="minimize",
                                            sampler=optuna.samplers.TPESampler(seed=args.random_state))
            else:
                study = optuna.create_study(direction="maximize",
                                            sampler=optuna.samplers.TPESampler(seed=args.random_state))
            n_trials = args.n_iter

            try:
                study.optimize(objective_with_params, n_trials=n_trials)  # Begin study
            except Exception as e:
                log_to_file("Error: " + str(e), file=output_f)

                return
            print(f"Best value: {study.best_value}, Best params: {study.best_trial.params}")
            params = study.best_trial.params  # Set best parameters
            best_score = study.best_value
            if emethod == 'spectralclustering':
                emodel = SpectralClustering(random_state=args.random_state,**params)
            elif emethod == 'hdbscan':
                emodel = HDBSCAN(**params)
            elif emethod == 'kmeans':
                emodel = KMeans(random_state=args.random_state, **params)



            if emethod in clusteringmodels:  # spectral clustering and kmeans does not work with train test split
                cancrossvalidate = False
                best_random = emodel.fit(X)
                results['labels'] = best_random.labels_.tolist()




        else:  # Don't parameter tune

            if emethod == 'spectralclustering':

                estimator = SpectralClustering(n_clusters=args.num_clusters, affinity='nearest_neighbors',
                                               random_state=args.random_state)

            elif emethod == 'kmeans':

                estimator = KMeans(n_clusters=args.num_clusters, random_state=args.random_state)

            elif emethod == 'hdbscan':
                log_to_file("num_clusters ignored, hdbscan autodetermines.", file=output_f)
                estimator = HDBSCAN(min_cluster_size= args.min_cluster_size_start, min_samples=args.min_samples_start)

            # Fit the clustering model

            try:
                best_random = estimator.fit(X)
                best_score = 0

                labels = best_random.labels_
                if np.all(labels == -1):
                    log_to_file("All points classified as noise. Try changing your clustering parameters.", file=output_f)
                results['labels'] = labels.tolist()


            except Exception as e:
                log_to_file(f"Error during clustering with {emethod}: {str(e)}", file=output_f)
                return








        # if model save is enabled
        if not args.disable_model_save:
            print("Saving best model:")

            model = emethod + '_model.joblib'
            buffer = BytesIO()
            dump(best_random, buffer)
            if buffer.tell() == 0:
                log_to_file(f'Saving {emethod} model joblib file failed: filesize 0', file=output_f)
            elif buffer.tell() >= 1024*1024*1024: #One GB
                log_to_file(f'Saving {emethod} model joblib file failed: file size is larger than 1 GB', file=output_f)
            else:
                buffer.seek(0)
                try:
                    S3_CONNECTION['client'].put_object(
                        Bucket='classify',
                        Key=quote(filename + '_' + model),
                        Body=buffer.getvalue()
                    )
                except Exception as e:
                    log_to_file(f'Saving {emethod} model joblib file failed: {str(e)}', file=output_f)

            buffer = BytesIO()
            dump(scaler, buffer)
            buffer.seek(0)
            S3_CONNECTION['client'].put_object(
                Bucket='classify',
                Key=quote(filename + '_scaler.joblib'),
                Body=buffer.getvalue()
            )

        # Get test set predictions & metrics
        print("Calculating prediction across entire training set")
        try:
            train_results = clusteringstats(best_random, X, None, False, emethod, S3_CONNECTION, filename, None, args, True)

            silhouette_score, davies_bouldin_score, calinski_harabasz_score = train_results

        except Exception as e:

            log_to_file(
                f"Error in stats {e}",
                file=output_f)
            silhouette_score, davies_bouldin_score, calinski_harabasz_score = -1


        results.update({
            'silhouette_score': silhouette_score, 'davies_bouldin_score': davies_bouldin_score, 'calinski_harabasz_score': calinski_harabasz_score, 'best_score': best_score
        })


        # if args.shap_feature_explainability:
        #     for key, value in json.loads(shap_importance_json).items():
        #         results['shap_' + key] = value


    except Exception as e:
        print(f"Error: {e}")
        traceback.print_exc()
        results.update({key: -1 for key in results})

    # print(f"labels: {results['labels']}")

    return results