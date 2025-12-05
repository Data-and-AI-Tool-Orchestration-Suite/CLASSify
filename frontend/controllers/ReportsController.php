<?php

use GuzzleHttp\Client;

include_once MODELS_DIR . 'Report.php';
include_once MODELS_DIR . 'Results.php';

class ReportsController {

    private static function getBearerToken()
    {
        $authHeader = null;
        // Check common ways headers are populated
        if (isset($_SERVER['HTTP_AUTHORIZATION'])) {
            $authHeader = trim($_SERVER['HTTP_AUTHORIZATION']);
        } elseif (isset($_SERVER['Authorization'])) { // Some SAPI/server configurations
            $authHeader = trim($_SERVER['Authorization']);
        } elseif (function_exists('getallheaders')) {
            $headers = getallheaders();
            // getallheaders() can return keys in different cases
            if (isset($headers['Authorization'])) {
                $authHeader = trim($headers['Authorization']);
            } elseif (isset($headers['authorization'])) { // Check for lowercase
                $authHeader = trim($headers['authorization']);
            }
        }

        if (!empty($authHeader)) {
            // Check if it's a Bearer token by matching 'Bearer <token>'
            // The 'i' makes the "Bearer" match case-insensitive
            if (preg_match('/^Bearer\s+(.*)$/i', $authHeader, $matches)) {
                return $matches[1]; // Return the token part
            }
        }
        return null; // No Bearer token found or header malformed
    }

    public static function prepare(User $user, string $uuid) {
        global $rootURL;
        $results = null;
        try{
            $user_id = $user->getId();
            $results = Report::withUUID($uuid);
            $report_uuid = $results->getUUID();
        } catch (Exception $e) {
            $results = null;
        }

        if (is_null($results)) {
            $_SESSION['FLASH_ERROR'] = "No data exists with id '$uuid'";
            header('Location: ' . $rootURL . '/result');
        }
        if ($user_id !== $results->getUser_uuid()) {
            $_SESSION['FLASH_ERROR'] = "You do not have permission to start this job.";
            header('Location: ' . $rootURL . '/result');
        }


        require REPORTS_VIEWS_DIR . 'prepare.php';
    }

    public static function listDT(User $user) {
        header('Content-Type: application/json');
        try {
            $start = 0;
            if (isset($_GET['start']))
                $start = intval($_GET['start']);
            $length = 0;
            if (isset($_GET['length']))
                $length = intval($_GET['length']);
            $filter = '';
            if (isset($_GET['search']['value']))
                $filter = $_GET['search']['value'];
            $order_by = '';
            if (isset($_GET['order'][0]['column']))
                $order_by = $_GET['order'][0]['column'];

            if ($order_by == '0') #This is stupid but fixes sorting problem (because datatable columns dont match up with SQL columns)
                $order_by = '2';
            if ($order_by == '1')
                $order_by = '3';
            if ($order_by == '2')
                $order_by = '4';

            $order_dir = 'desc';
            if (isset($_GET['order'][0]['dir']))
                $order_dir = $_GET['order'][0]['dir'];
            
            $reports = array();
            $idx = $start;
            $results = Report::listForDatatable($start, $length, $order_by, $order_dir, $filter, $user->getId());
            foreach ($results as $result) {
                $data_row = $result->jsonSerialize();
                $data_row['DT_RowId'] = $idx++;
                array_push($reports, $data_row); 
            }

            echo json_encode(
                array(
                    'draw' => (isset($_GET['draw'])) ? intval($_GET['draw']) : 0,
                    'recordsTotal' => intval(Report::countForDatatable($user->getId())),
                    'recordsFiltered' => intval(Report::countFilteredForDatatable($filter, $user->getId())),
                    'data' => $reports
                )
            );
        } catch (Exception $e) {
            echo json_encode(
                array(
                    'draw' => (isset($_GET['draw'])) ? intval($_GET['draw']) : 0,
                    'recordsTotal' => 0,
                    'recordsFiltered' => 0,
                    'data' => array()
                )
            );
        }
    }

    public static function submit(User $user) {
        global $api_url;
        global $api_key;
        header("Content-Type: application/json");
        $success = false;
        $message = "";
        $report = "";
        
        try {
            if (empty($_FILES['file'])) {
                $message = "You must supply a report.";
            } else if (substr($_FILES['file']['name'], -4) != ".csv") {
                $message = "You must upload a CSV file ending in \".csv\"";
            } else {
                $user_uuid = $user->getId();

                if (Report::isPresent($_FILES['file']['name'], $user_uuid)){
                    $message = $_FILES['file']['name']." already exists for this user.";
                    $success = false;
                } else {
                    // save to DB
                    $report = Report::create($_FILES['file']['name'], date('Y-m-d H:i:s'), 'Preview', $user_uuid, null, "", null);
                    $message = "File uploaded.";

                    $guzzleClient = new Client();
                    $postDataMultipart = [
                        [
                            'name'     => 'file', // This is the field name Flask will expect for the file
                            'contents' => fopen($_FILES['file']['tmp_name'], 'r'),
                            'filename' => $_FILES['file']['name'] // It's good practice to send the original filename
                        ],
                        [
                            'name'     => 'user_uuid', // This will be another form field
                            'contents' => $user_uuid
                        ]
                    ];
                    $response = $guzzleClient->post($api_url."/get_column_types", [
                        "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                        'multipart' => $postDataMultipart,
                    ]);
                    $statusCode = $response->getStatusCode();
                    $bodyContents = (string) $response->getBody();
                    if ($statusCode >= 200 && $statusCode < 300) {
                        $parsedData = json_decode($bodyContents, true);
                        if ($parsedData['success']) {
                            $success = true;
                        }
                    } else {
                        $message = 'Response failed with HTML status code '.$statusCode;
                    }
                }
            }
            if ($success) {
                $ret = array('success' => $success, 'message' => $message, 'report_uuid' => $report->getUUID(), 'column_types' => $parsedData);
            } else {
                $ret = array('success' => $success, 'message' => $message);
            }
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function submit_rerun(User $user) {
        global $api_key;
        global $api_url;
        header("Content-Type: application/json");
        $success = false;
        $message = "";
        $report = "";

        try {
            if (!isset($_POST['report_uuid'])) {
                $message = "You must supply a filename.";
            } else {
                $report_id = $_POST['report_uuid'];
                $old_report = Report::withUUID($report_id);
                $user_uuid = $user->getId();
                if ($user_uuid == $old_report->getUser_uuid()) {
                    $filename = $old_report->getFilename();
                    $original_filename = $old_report->getOriginal_Filename();
                    $guzzleClient = new Client();
                    $postData = [
                        "filename" => $filename,
                        "original_filename" => $original_filename,
                        "uuid" => $user_uuid
                    ];
                    $response = $guzzleClient->post($api_url."/copy_dataset", [
                        "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                        'json' => $postData,
                    ]);
                    $statusCode = $response->getStatusCode();
                    $bodyContents = (string) $response->getBody();
                    if ($statusCode >= 200 && $statusCode < 300) {
                        $parsedData = json_decode($bodyContents, true);
                        if ($parsedData['success']) {
                            $new_filename = $parsedData['message'];
                            $column_changes = $old_report->getColumn_changes();
                            $report = Report::create($new_filename, date('Y-m-d H:i:s'), 'Preview', $user_uuid, $column_changes, $original_filename, $old_report->getTaskId());
                            $message = "File uploaded.";
                            $success = true;
                        } else{
                            $message = $parsedData['message'];
                        }
                    } else {
                        $message = 'Response failed with HTML status code '.$statusCode;
                    }
                } else {
                    $message = 'You do not have permission to rerun this file.';
                }


            }
            if ($success) {
                $ret = array('success' => $success, 'message' => $message, 'report_uuid' => $report->getUUID(), 'new_filename' => $report->getFilename(), 'og_column_changes' => $column_changes);
            } else {
                $ret = array('success' => $success, 'message' => $message);
            }
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function uploadTestset(User $user) {
        global $api_url;
        global $api_key;
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            if (empty($_FILES['file'])) {
                $message = "You must supply a report.";
            } else if (substr($_FILES['file']['name'], -4) != ".csv") {
                $message = "You must upload a CSV file ending in \".csv\"";
            } else if (!isset($_POST['data_types']) || !isset($_POST['retest']) || !isset($_POST['report_uuid'])){
                $message = "You must supply datatypes and report_uuid";
            } else {
                $report_uuid = $_POST['report_uuid'];
                $report = Report::withUUID($report_uuid);
                $user_uuid = $user->getId();
                if (is_null($report)) {
                    $message = 'Could not upload testset to invalid report';
                } else {
                    if ($user_uuid == $report->getUser_uuid()) {
                        $training_filename = $report->getFilename();
                        if ($_POST['retest'] == 'true') {
                            $file_name = str_replace('.csv', '_' . $user_uuid . '_retest.csv', $training_filename);
                        } else {
                            $file_name = str_replace('.csv', '_' . $user_uuid . '_testset.csv', $training_filename);
                        }
                        $guzzleClient = new Client();
                        $postDataMultipart = [
                            [
                                'name'     => 'file', // This is the field name Flask will expect for the file
                                'contents' => fopen($_FILES['file']['tmp_name'], 'r'),
                                'filename' => $_FILES['file']['name'] // It's good practice to send the original filename
                            ],
                            [
                                'name'     => 'filename', // This will be another form field
                                'contents' => $file_name
                            ],
                            [
                                'name'     => 'data_types',
                                'contents' => $_POST['data_types']
                            ],
                            [
                                'name'     => 'retest',
                                'contents' => $_POST['retest']
                            ]
                        ];
                        $response = $guzzleClient->post($api_url."/upload_testset", [
                            "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                            'multipart' => $postDataMultipart,
                        ]);
                        $statusCode = $response->getStatusCode();
                        $bodyContents = (string) $response->getBody();
                        if ($statusCode >= 200 && $statusCode < 300) {
                            $parsedData = json_decode($bodyContents, true);
                            if ($parsedData['success']) {
                                $success = true;
                                $message = 'Testset successfully uploaded';
                            } else {
                                $message = $parsedData['message'];
                            }
                        } else {
                            $message = 'Response failed with HTML status code '.$statusCode;
                        }
                    } else {
                        $message = 'You do not have permission to upload testset';
                    }

                }
            }
            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function startTrainingJob(User $user) {
        global $api_key;
        global $api_url;
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            if (!isset($_POST['options']) || !isset($_POST['report_uuid'])) {
                $message = "No options or report UUID supplied";
            } else {
                $options = $_POST['options'];
                if (gettype($options) == 'string') {
                    $options = json_decode($options, true);
                }
                $report_uuid = $_POST['report_uuid'];
                $user_uuid = $user->getId();
                $report = Report::withUUID($report_uuid);
                if (is_null($report)) {
                    $message = 'Could not find report';
                } else {
                    if ($user_uuid == $report->getUser_uuid()) {
                        $filename = $report->getFilename();
                        $filename_with_user_id = substr($filename, 0, -4).'_'.$user_uuid.'.csv';

                        $guzzleClient = new Client();
                        $postData = [
                            "filename" => $filename_with_user_id,
                            "options" => $options
                        ];
                        $response = $guzzleClient->post($api_url."/train", [
                            "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                            'json' => $postData,
                        ]);
                        $statusCode = $response->getStatusCode();
                        $bodyContents = (string) $response->getBody();
                        if ($statusCode >= 200 && $statusCode < 300) {
                            $parsedData = json_decode($bodyContents, true);
                            if ($parsedData['success']) {
                                $task_id = $parsedData['task_id'];
                                $report = Report::withFilename($filename, $user_uuid);
                                $report_uuid = $report->getUUID();
                                $report->updateTaskId($report_uuid, $task_id);
                                $success = true;
                            } else {
                                $message = $parsedData['message'];
                            }
                        } else {
                            $message = 'Response failed with HTML status code '.$statusCode;
                        }
                    } else {
                        $message = 'You do not have permissions to begin training job for this file';
                    }

                }
            }
            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function retestModels(User $user) {
        global $api_key;
        global $api_url;
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            if (!isset($_POST['models']) || !isset($_POST['report_uuid']) || !isset($_POST['class_column'])) {
                $message = "No models or report ID supplied";
            } else {
                $models = $_POST['models'];
                $report_uuid = $_POST['report_uuid'];
                $class_column = $_POST['class_column'];
                $report = Report::withUUID($report_uuid);
                $user_uuid = $user->getId();
                if ($user_uuid == $report->getUser_uuid()) {
                    $filename = $report->getFilename();
                    $testset_name = substr($filename, 0, -4).'_'.$user_uuid.'_retest';


                    $guzzleClient = new Client();
                    $postData = [
                        "filenames" => $models,
                        "testset" => $testset_name,
                        "class_column" => $class_column
                    ];
                    $response = $guzzleClient->post($api_url."/retest_model", [
                        "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                        'json' => $postData,
                    ]);
                    $statusCode = $response->getStatusCode();
                    $bodyContents = (string) $response->getBody();
                    if ($statusCode >= 200 && $statusCode < 300) {
                        $parsedData = json_decode($bodyContents, true);
                        if ($parsedData['success']) {
                            $message = $parsedData['message'];
                            $success = true;
                        } else {
                            $message = $parsedData['message'];
                        }
                    } else {
                        $message = 'Response failed with HTML status code '.$statusCode;
                    }
                } else {
                    $message = 'You do not have permission to re-test this file';
                }


            }
            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function setColumn_changes(User $user) {
        global $api_url;
        global $api_key;
        header("Content-Type: application/json");
        $success = false;
        $message = "";


        try {
            if (!isset($_POST['column_changes']) || !isset($_POST['report_uuid'])) {
                $message = "No column changes or report_uuid supplied";
            } else {
                $data_types = $_POST['column_changes'];
                $report_uuid = $_POST['report_uuid'];
                $user_uuid = $user->getId();
                $report = Report::withUUID($report_uuid);
                if (is_null($report)) {
                    $message = 'Invalid report';
                } else {
                    if ($user_uuid == $report->getUser_uuid()) {
                        $filename = $report->getFilename();
                        $filename_with_user_id = substr($filename, 0, -4).'_'.$user_uuid.'.csv';
                        $guzzleClient = new Client();
                        $postData = [
                            "filename" => $filename_with_user_id,
                            "data_types" => $data_types,
                            "report_uuid" => $report_uuid
                        ];
                        $response = $guzzleClient->post($api_url."/change_column_types", [
                            "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                            'json' => $postData,
                        ]);
                        $statusCode = $response->getStatusCode();
                        $bodyContents = (string) $response->getBody();
                        if ($statusCode >= 200 && $statusCode < 300) {
                            $parsedData = json_decode($bodyContents, true);
                            if ($parsedData['success']) {
                                $column_changes = json_encode($parsedData['data_types']);
                                $report = Report::withFilename($filename, $user_uuid);
                                $uuid = $report->getUUID();
                                $report->updateColumn_changes($uuid, $column_changes);
                                $success = true;
                                $message = 'Dataset updated.';
                            } else {
                                $message = $parsedData['message'];
                            }
                        } else {
                            $message = 'Response failed with HTML status code '.$statusCode;
                        }
                    } else {
                        $message = 'You do not have permission to change columns for this dataset';
                    }
                }

            }
            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function getClassColumnValues(User $user) {
        global $api_url;
        global $api_key;
        header("Content-Type: application/json");
        $success = false;
        $message = "";


        try {
            if (!isset($_GET['class_column']) || !isset($_GET['report_uuid'])) {
                $message = "No class_column or report_uuid supplied";
            } else {
                $class_column = $_GET['class_column'];
                $report_uuid = $_GET['report_uuid'];
                $user_uuid = $user->getId();
                $report = Report::withUUID($report_uuid);
                if (is_null($report)) {
                    $message = 'Invalid report';
                } else {
                    if ($user_uuid == $report->getUser_uuid()) {
                        $filename = $report->getFilename();
                        $filename_with_user_id = substr($filename, 0, -4).'_'.$user_uuid.'.csv';
                        $guzzleClient = new Client();
                        $response = $guzzleClient->get($api_url."/get_class_column_values", [
                            "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                            'query' => ["filename" => $filename_with_user_id, "class_column" => $class_column],
                            'stream' => true
                        ]);
                        $statusCode = $response->getStatusCode();
                        $bodyContents = (string) $response->getBody();
                        if ($statusCode >= 200 && $statusCode < 300) {
                            $parsedData = json_decode($bodyContents, true);
                            if ($parsedData['success']) {
                                $success = true;
                                $message = $parsedData['values'];
                            } else {
                                $message = $parsedData['error'];
                            }
                        } else {
                            $message = 'Response failed with HTML status code '.$statusCode;
                        }
                    } else {
                        $message = 'You do not have permission to get information for this dataset.';
                    }
                }

            }
            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function setClassColumnMapping(User $user) {
        global $api_url;
        global $api_key;
        header("Content-Type: application/json");
        $success = false;
        $message = "";


        try {
            if (!isset($_POST['class_column']) || !isset($_POST['report_uuid']) || !isset($_POST['mapping'])) {
                $message = "No class_column or report_uuid supplied";
            } else {
                $class_column = $_POST['class_column'];
                $report_uuid = $_POST['report_uuid'];
                $mapping = $_POST['mapping'];
                $user_uuid = $user->getId();
                $report = Report::withUUID($report_uuid);
                if (is_null($report)) {
                    $message = 'Invalid report';
                } else {
                    if ($user_uuid == $report->getUser_uuid()) {
                        $filename = $report->getFilename();
                        $filename_with_user_id = substr($filename, 0, -4).'_'.$user_uuid.'.csv';
                        $guzzleClient = new Client();
                        $postData = [
                            "filename" => $filename_with_user_id,
                            "class_column" => $class_column,
                            "mapping" => $mapping
                        ];
                        $response = $guzzleClient->post($api_url."/set_class_column_mapping", [
                            "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                            'json' => $postData,
                        ]);
                        $statusCode = $response->getStatusCode();
                        $bodyContents = (string) $response->getBody();
                        if ($statusCode >= 200 && $statusCode < 300) {
                            $parsedData = json_decode($bodyContents, true);
                            if ($parsedData['success']) {
                                $success = true;
                            } else {
                                $message = $parsedData['error'];
                            }
                        } else {
                            $message = 'Response failed with HTML status code '.$statusCode;
                        }
                    } else {
                        $message = 'You do not have permission to get information for this dataset.';
                    }
                }

            }
            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function reportExists() {
        PostgresDB::resetTenant();
        global $api_key;
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            $receivedAPIkey = ReportsController::getBearerToken();
            if ($receivedAPIkey !== null && hash_equals($api_key, $receivedAPIkey)) {
                if (!isset($_GET['report_uuid'])) {
                    $message = "No report ID provided";
                } else {
                    $report_uuid = $_GET['report_uuid'];
                    $report = Report::withUUID($report_uuid);
                    if ($report !== null) {
                        $success = true;
                        $message = 'Report exists';
                    } else {
                        $message = 'Report not found';
                    }
                }
            } else {
                $message = 'Unauthorized API key';
            }

            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function prepareParameters(User $user) {
        global $api_key;
        global $api_url;
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            if (!isset($_GET['report_uuid'])) {
                $message = "No UUID provided";
            } else {
                $user_uuid = $user->getId();
                $report_uuid = $_GET['report_uuid'];
                $report = Report::withUUID($report_uuid);
                if ($report !== null) {
                    if ($user_uuid == $report->getUser_uuid()) {
                        $task_id = $report->getTaskId();
                        if ($task_id !== null) {
                            $guzzleClient = new Client();
                            $postData = [
                                "task_id" => $task_id
                            ];
                            $response = $guzzleClient->post($api_url."/get_parameters", [
                                "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                                'json' => $postData,
                            ]);
                            $statusCode = $response->getStatusCode();
                            $bodyContents = (string) $response->getBody();
                            if ($statusCode >= 200 && $statusCode < 300) {
                                $parsedData = json_decode($bodyContents, true);
                                if ($parsedData['success']) {
                                    $parameters = $parsedData['parameters'];
                                }
                            } else {
                                $message = 'Response failed with HTML status code '.$statusCode;
                            }
                        }
                        $class_column = Report::determineClassColumn($report_uuid);
                        $success = true;
                    } else {
                        $message = 'You do not have permissions to get parameters';
                    }
                }
                else {
                    $message = "Report not found";
                }

            }
            if ($success) {
                if ($task_id !== null) {
                    $ret = array('success' => $success, 'message' => $message, 'task_id' => $task_id, 'class_column' => $class_column, 'parameters' => $parameters);
                } else {
                    $ret = array('success' => $success, 'message' => $message, 'task_id' => $task_id, 'class_column' => $class_column);
                }
            } else {
                $ret = array('success' => $success, 'message' => $message);
            }
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function getJobStatus(User $user) {
        header("Content-Type: application/json");
        $success = false;
        $message = "";
        try {
            if (!isset($_GET['report_uuid']) && !isset($_GET['filename'])) {
                $message = "A report UUID or filename must be provded";
            } else {
                $user_uuid = $user->getId();
                if (isset($_GET['report_uuid'])) {
                    $report_uuid = $_GET['report_uuid'];
                    $report = Report::withUUID($report_uuid);
                } else {
                    $filename = $_GET['filename'];
                    $report = Report::withFilename($filename, $user_uuid);
                }
                if ($user_uuid == $report->getUser_uuid()) {
                    $status = $report->getStatus();
                    $success = true;
                    $message = 'Retrieved status';
                } else {
                    $message = "You do not have permissions to get job status";
                }
            }
            if ($success) {
                $ret = array('success' => $success, 'message' => $message, 'status' => $status);
            } else {
                $ret = array('success' => $success, 'message' => $message);
            }
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function getMLOpts(User $user) {
        global $api_url;
        global $api_key;
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            if (!isset($_GET['unsstate'])) {
                $message = "No state provided";
            } else {
                $unsstate = $_GET['unsstate'];
                if ($unsstate === '1') { //Supervised parameters
                    $url = $api_url."/get-ml-options";
                } else { //unsupervised parameters
                    $url = $api_url."/get-ml-options-uns";
                }
                $guzzleClient = new Client();
                $response = $guzzleClient->get($url, [
                    "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                ]);
                $statusCode = $response->getStatusCode();
                $bodyContents = (string) $response->getBody();
                if ($statusCode >= 200 && $statusCode < 300) {
                    $parsedData = json_decode($bodyContents, true);
                    $success = true;
                } else {
                    $message = 'Response failed with HTML status code '.$statusCode;
                }

            }
            if ($success) {
                $ret = array('success' => $success, 'message' => $message, 'parameters' => $parsedData);
            } else {
                $ret = array('success' => $success, 'message' => $message);
            }
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $message = $e->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
            $ret = array('success' => false, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function getColumn_changes(User $user) {
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            if (!isset($_GET['report_uuid'])) {
                $message = "No filename provided";
            } else {
                $report_uuid = $_GET['report_uuid'];
                $report = Report::withUUID($report_uuid);
                $user_uuid = $user->getId();
                if ($user_uuid == $report->getUser_uuid()) {
                    $column_changes = $report->getColumn_changes();
                    $success = true;
                } else {
                    $message = 'You do not have permissions to get column changes';
                }

            }
            if ($success) {
                $ret = array('success' => $success, 'message' => $message, 'column_changes' => $column_changes);
            } else {
                $ret = array('success' => $success, 'message' => $message);
            }
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function delete_retest(User $user) {
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            if (!isset($_POST['report_id']) || !isset($_POST['suffix'])) {
                $message = "No report ID or suffix provided.";
            }
            else {
                $failed = false;
                $report_id = $_POST['report_id'];
                $suffix = $_POST['suffix'];
                if (is_string($suffix)) {
                    $suffix = array($suffix);
                }
                $report = Report::withUUID($report_id);
                $user_id = $user->getId();

                if ($user_id === $report->getUser_uuid()) {
                    $report_filename = $report->getFilename();
                    foreach ($suffix as $file_suffix) {
                        $full_filename = substr($report_filename, 0, -4) . '_' . $user_id . $file_suffix;
                        $results_file = './results/' . $full_filename;
                        if (file_exists($results_file)) {
                            if (!unlink($results_file)) {
                                $message = 'Failed to delete results file.';
                                $failed = true;
                            }
                        }
                        else {
                            $message = 'File not found.';
                            $success = true;
                        }
                    }
                    if (!$failed) {
                        $success = true;
                        $message = 'Files successfully deleted.';
                    }
                } else {
                    $message = "You do not have permission to delete this file";
                }

            }
        } catch (Exception $ex) {
            $message = $ex->getMessage();
        }


        echo json_encode(array('success' => $success, 'message' => $message));
    }

    public static function updatecomment(User $user) {
        header('Content-Type: application/json');
        $success = false;
        $message = "";

        try {
            if (!isset($_POST['uuid']) || !isset($_POST['comment'])) {
                $message = "No UUID or comment provided.";
            }
            else {
                $report_id = $_POST['uuid'];
                $comment = $_POST['comment'];
                $report = Report::withUUID($report_id);
                $user_id = $user->getId();

                if ($user_id === $report->getUser_uuid()) {
                    $success = Report::updateComments($report_id, $comment);
                    if (!$success) {
                        $message = 'Failed to update comments.';
                    }
                } else {
                    $message = "You do not have permission to update comments";
                }

            }
        } catch (Exception $ex) {
            $message = $ex->getMessage();
        }


        echo json_encode(array('success' => $success, 'message' => $message));
    }

    public static function downloadImage(User $user) {
        $success = false;
        $message = "";
        try {
            if ((!isset($_POST['report_uuid']) && (!isset($_POST['filename']))) || !isset($_POST['image_suffix'])) {
                $message = "No report ID/filename or suffix provided.";
            }
            else {
                $image_suffix = $_POST['image_suffix'];
                $user_uuid = $user->getId();
                if (isset($_POST['report_uuid'])) {
                    $report_uuid = $_POST['report_uuid'];
                    $report = Report::withUUID($report_uuid);
                } else {
                    $filename = $_POST['filename'];
                    $report = Report::withFilename($filename, $user_uuid);
                }
                if ($user_uuid == $report->getUser_uuid()) {
                    $report_name = $report->getFilename();
                    $report_name = substr($report_name, 0, -4);
                    $file_name = $report_name . '_' . $user_uuid . $image_suffix;
                    $file_path = 'visualizations/' . $file_name;
                    if (file_exists($file_path)) {
                        header('Content-Type: image/png');
                        header('Content-Disposition: attachment; filename="' . basename($file_name) . '"');
                        $success = true;

                        $file_data = base64_encode(file_get_contents($file_path));
                        echo $file_data;
                        exit;
                    } else {
                        $message = "File not found!";
                    }
                } else {
                    $message = "You do not have permission to download this image";
                }

            }
            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

//    public static function downloadFile(User $user) { #USE REPORT ID AND ENDING SUBSTRING OF EACH FILE
//        header("Content-Type: application/json");
//        $success = false;
//        $message = "";
//        try {
//            if (!isset($_POST['report_id']) || !isset($_POST['suffix'])) {
//                $message = "No report ID or suffix provided.";
//            }
//            else {
//                $report_id = $_POST['report_id'];
//                $suffix = $_POST['suffix'];
//                $report = Report::withUUID($report_id);
//                $user_id = $user->getId();
//                if ($user_id === $report->getUser_uuid()) {
//                    $report_filename = $report->getFilename();
//                    $full_filename = substr($report_filename, 0, -4) . '_' . $user_id . $suffix;
//                    $s3Client = S3Utility::createConnection("classify_s3");
//
//                    $presignedLink = $s3Client->generatePresignedUrlDownload("classify", $full_filename);
//                    $success = true;
//                } else {
//                    $message = 'You do not have permission to download this file';
//                }
//
//            }
//            if ($success) {
//                $ret = array('success' => $success, 'message' => 'yippee', 'url' => $presignedLink);
//                echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
//            } else {
//                $ret = array('success' => $success, 'message' => $message);
//                echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
//            }
//        } catch (Exception $e) {
//            $ret = array('success' => false, 'message' => $e->getMessage());
//            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
//        }
//    }

    public static function downloadFile(User $user) { #USE REPORT ID AND ENDING SUBSTRING OF EACH FILE
        global $api_url;
        global $api_key;

        header("Content-Type: application/json");
        $success = false;
        $message = "";
        try {
            if (!isset($_POST['report_id']) || !isset($_POST['suffix'])) {
                $message = "No report ID or suffix provided.";
            }
            else {
                $report_id = $_POST['report_id'];
                $suffix = $_POST['suffix'];
                $report = Report::withUUID($report_id);
                $user_id = $user->getId();
                if ($user_id === $report->getUser_uuid()) {
                    $report_filename = $report->getFilename();
                    $full_filename = substr($report_filename, 0, -4) . '_' . $user_id . $suffix;

                    $guzzleClient = new Client();
                    $response = $guzzleClient->get($api_url."/download-dataset", [
                        "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                        'query' => ["filename" => $full_filename],
                        'stream' => true
                    ]);
                    $statusCode = $response->getStatusCode();
                    if ($statusCode >= 200 && $statusCode < 300) {
                        header('Content-Type: ' . $response->getHeaderLine('Content-Type'));
                        header('Content-Disposition: ' . $response->getHeaderLine('Content-Disposition'));
                        header('Content-Length: ' . $response->getHeaderLine('Content-Length'));
                        header('Access-Control-Expose-Headers: Content-Disposition');
                        $bodyStream = $response->getBody();
                        while (!$bodyStream->eof()) {
                            echo $bodyStream->read(1024*8); // Read and output in 8KB chunks
                        }

                        exit; // Stop script execution to prevent any other output
                    } else {
                        http_response_code($response->getStatusCode());
                        header('Content-Type: application/json');
                        $message = 'Response failed with HTML status code '.$statusCode;
                    }
                    $success = true;
                } else {
                    $message = 'You do not have permission to download this file';
                }

            }
            if ($success) {
                $ret = array('success' => $success, 'message' => 'yippee');
                echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
            } else {
                $ret = array('success' => $success, 'message' => $message);
                echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
            }
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function downloadShapFile(User $user) { #USE REPORT ID AND ENDING SUBSTRING OF EACH FILE
        global $api_url;
        global $api_key;

        header("Content-Type: application/json");
        $success = false;
        $message = "";
        try {
            if (!isset($_POST['report_id']) || !isset($_POST['suffix'])) {
                $message = "No report ID or suffix provided.";
            }
            else {
                $report_id = $_POST['report_id'];
                $suffix = $_POST['suffix'];
                $report = Report::withUUID($report_id);
                $user_id = $user->getId();
                if ($user_id === $report->getUser_uuid()) {
                    $report_filename = $report->getFilename();
                    $full_filename = substr($report_filename, 0, -4) . '_' . $user_id . $suffix;

                    $guzzleClient = new Client();
                    $response = $guzzleClient->get($api_url."/download-shap-dataset", [
                        "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                        'query' => ["filename" => $full_filename],
                        'stream' => true
                    ]);
                    $statusCode = $response->getStatusCode();
                    if ($statusCode >= 200 && $statusCode < 300) {
                        header('Content-Type: ' . $response->getHeaderLine('Content-Type'));
                        header('Content-Disposition: ' . $response->getHeaderLine('Content-Disposition'));
                        header('Content-Length: ' . $response->getHeaderLine('Content-Length'));
                        header('Access-Control-Expose-Headers: Content-Disposition');
                        $bodyStream = $response->getBody();
                        while (!$bodyStream->eof()) {
                            echo $bodyStream->read(1024*8); // Read and output in 8KB chunks
                        }

                        exit; // Stop script execution to prevent any other output
                    } else {
                        http_response_code($response->getStatusCode());
                        header('Content-Type: application/json');
                        $message = 'Response failed with HTML status code '.$statusCode;
                    }
                    $success = true;
                } else {
                    $message = 'You do not have permission to download this file';
                }

            }
            if ($success) {
                $ret = array('success' => $success, 'message' => 'yippee');
                echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
            } else {
                $ret = array('success' => $success, 'message' => $message);
                echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
            }
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function downloadShapRowGraph(User $user) { #USE REPORT ID AND ENDING SUBSTRING OF EACH FILE
        global $api_url;
        global $api_key;

        header("Content-Type: application/json");
        $success = false;
        $message = "";
        try {
            if (!isset($_POST['report_id']) || !isset($_POST['suffix']) || !isset($_POST['row_num']) || !isset($_POST['train_test'])) {
                $message = "No report ID or suffix provided.";
            }
            else {
                $report_id = $_POST['report_id'];
                $suffix = $_POST['suffix'];
                $row_num = $_POST['row_num'];
                $train_test = $_POST['train_test'];
                $report = Report::withUUID($report_id);
                $user_id = $user->getId();
                if ($user_id === $report->getUser_uuid()) {
                    $report_filename = $report->getFilename();
                    $full_filename = substr($report_filename, 0, -4) . '_' . $user_id . $suffix;

                    $guzzleClient = new Client();
                    $response = $guzzleClient->get($api_url."/download-shap-row-graph", [
                        "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                        'query' => ["filename" => $full_filename, "row_num" => $row_num, 'train_test' => $train_test],
                        'stream' => true
                    ]);
                    $statusCode = $response->getStatusCode();
                    if ($statusCode >= 200 && $statusCode < 300) {
                        // Set the Content-Type header based on what Flask sent
                        header('Content-Type: ' . $response->getHeaderLine('Content-Type'));

                        // Stream the image data directly from Flask's response to PHP's output
                        $bodyStream = $response->getBody();
                        while (!$bodyStream->eof()) {
                            echo $bodyStream->read(1024 * 16); // Read and output in chunks
                        }

                        exit; // Stop script execution to prevent any other output
                    } else {
                        http_response_code($response->getStatusCode());
                        header('Content-Type: application/json');
                        $message = 'Response failed with HTML status code '.$statusCode;
                    }
                    $success = true;
                } else {
                    $message = 'You do not have permission to download this file';
                }

            }
            if ($success) {
                $ret = array('success' => $success, 'message' => 'yippee');
                echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
            } else {
                $ret = array('success' => $success, 'message' => $message);
                echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
            }
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function exportResults(User $user) {
        $file_path = 'results/';
        $success = false;
        $message = "";
        try {
            if (!isset($_POST['report_id']) || !isset($_POST['suffix'])) {
                $message = "No report ID or suffix provided.";
            }
            else {
                $report_id = $_POST['report_id'];
                $suffix = $_POST['suffix'];
                $report = Report::withUUID($report_id);
                $user_id = $user->getId();
                if ($user_id === $report->getUser_uuid()) {
                    $report_filename = $report->getFilename();
                    $full_filename = substr($report_filename, 0, -4) . '_' . $user_id . $suffix;
                    $file_path = $file_path . $full_filename;
                    if (file_exists($file_path)) {
                        header('Content-Type: application/octet-stream');
                        header('Content-Disposition: attachment; filename="' . basename($full_filename) . '"');
                        readfile($file_path);
                        $success = true;
                        exit;
                    } else {
                        $message = "File not found!";
                        $message = $file_path;
                    }
                } else {
                    $message = "You do not have permission to download this file";
                }

            }
            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
        // Check if the file exists

    }

    public static function update() {
        PostgresDB::resetTenant();
        global $api_key;
        header("Content-Type: application/json");
        $success = false;
        $message = "";
        $uuid = "";
        try {
            $receivedAPIkey = ReportsController::getBearerToken();
            if ($receivedAPIkey !== null && hash_equals($api_key, $receivedAPIkey)) {
                if (!isset($_POST['report_uuid'])){
                    $message = "You must supply a report ID.";
                } else if (!isset($_POST['status'])){
                    $message = "You must supply a status.";
                } else if (!isset($_POST['auth'])){
                    $message = "You must supply an auth key.";
                } else {
                    if ($_POST['auth'] == 'yeehaw') {
                        if (!isset($_POST['report_file'])){
                            $_POST['report_file'] = null;
                        }
                        if (!isset($_POST['results_file'])) {
                            $_POST['results_file'] = null;
                        }

                        try{
                            $report_id = $_POST['report_uuid'];
                            $report = Report::withUUID($report_id);
                            $user_uuid = $report->getUser_uuid();
                            $tenant_id = $report->getTenantId();
                            PostgresDB::setTenant($tenant_id);
                            $report->updateStatus($report_id, $_POST['status']);
                            $results = Results::create($report_id, date('Y-m-d H:i:s'), $_POST['report_file'], $_POST['results_file'], $user_uuid);
                            $success = true;
                        } catch (Exception $e) {
                            $message = $e->getMessage();
                        }
                    } else {
                        $message = "Invalid auth key.";
                    }
                }
            } else {
                $message = 'Unauthorized API key';
            }
            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $ret = array('success' => $success, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
        echo json_encode(array('success' => $success, 'message' => $message, 'uuid' => $uuid));
    }

    public static function getAssociatedFiles(User $user) {
         header("Content-Type: application/json");
        $success = false;
        $message = "";
        $model_files = [];
        try {
            if(!isset($_GET['report_uuid'])){
                $message = 'You must supply a filename.';
            }
            else {
                $report_uuid = $_GET['report_uuid'];
                $user_uuid = $user->getId();
                $report = Report::withUUID($report_uuid);
                if ($user_uuid == $report->getUser_uuid()) {
                    $filename = $report->getFilename();
                    $key = substr($filename, 0, -4) . '_' . $user_uuid;
                    $s3Client = S3Utility::createConnection("classify_s3");
                    try {
                        $all_results = $s3Client->listBucketContents('classify', rawurlencode($key)); //Hopefully this is the same as python quote()
                        if ($all_results !== null) {
                            foreach ($all_results as $result) {
                                array_push($model_files, rawurldecode($result['Key']));
                            }
                            $success = true;
                        }
                    } catch (Exception $e) {
                        $message = $e->getMessage();
                    }

                } else {
                    $message = 'You do not have permission to view these files';
                }


            }
        } catch (Exception $ex) {
            $message = $ex->getMessage();
        }
        echo json_encode(array('success' => $success, 'message' => $message, 'files' => $model_files));
    }

    public static function delete(User $user) {
        global $api_url;
        global $api_key;
        header("Content-Type: application/json");
        $success = false;
        $message = "";
        $uuid = null;

        try {
            if(!isset($_POST['report_uuid'])){
                $message = 'You must supply a report uuid to view a report.';
            } else {
                $report_uuid = $_POST['report_uuid'];
                $user_uuid = $user->getId();
                $report = Report::withUUID($report_uuid);
                if ($user_uuid == $report->getUser_uuid()) {
                    $didDelete = Report::delete($report_uuid);
                    if ($didDelete) {
                        $filename = $report->getFilename();
                        $failed = false;
                        $name = substr($filename, 0, -4);
                        $name = $name . '_' . $user_uuid;
                        $files = scandir('./results');
                        foreach ($files as $file) {
                            if (is_file('./results/' . $file) && strpos($file, $name) !== false) {
                                if (!unlink('./results/' . $file)) {
                                    $failed = true;
                                }
                            }
                        }
                        $image_files = glob('./visualizations/*');
                        foreach ($image_files as $image) {
                            if (strpos($image, $name) !== false) { #If the filename exists in the image name, delete that image
                                if (!unlink($image)) {
                                    $failed = true;
                                }
                            }
                        }
                        if (!$failed) {
                            $success = true;
                            $message = "Successfully deleted dataset";
                        }
                    } else {
                        $message = "Could not delete dataset.";
                    }
                    try {
                        $original_filename = $report->getOriginal_Filename();
                        $guzzleClient = new Client();
                        $postData = [
                            "filename" => $filename,
                            "uuid" => $user_uuid,
                            "original_filename" => $original_filename
                        ];
                        $response = $guzzleClient->post($api_url."/delete_dataset", [
                            "headers" => ["Authorization" => "Bearer ".$api_key, 'Accept' => 'application/json'],
                            'json' => $postData,
                        ]);
                        $statusCode = $response->getStatusCode();
                        $bodyContents = (string) $response->getBody();
                        if ($statusCode >= 200 && $statusCode < 300) {
                            $parsedData = json_decode($bodyContents, true);
                            if ($parsedData['success']) {
                                $success = true;
                            }
                        } else {
                            $message = 'Response failed with HTML status code '.$statusCode;
                        }
                    } catch (Exception $e) {
                        $message = $e->getMessage();
                    }
                } else {
                    $message = 'You do not have permission to delete this file';
                }



            }
        } catch (Exception $ex) {
            $message = $ex->getMessage();
            if (str_contains($message, 'Invalid API key')) {
                $message = 'Invalid API key';
            }
        }

        

        echo json_encode(array('success' => $success, 'message' => $message));
    }

//    public static function csvToJson($fname) {
//        $doesContainClass = false;
//
//        // open csv file
//        if (!($fp = fopen($fname, 'r'))) {
//            die("Can't open file...");
//        }
//
//        //read csv headers
//        $key = fgetcsv($fp, null, ",");
//        if (in_array("class", $key)) {
//            $doesContainClass = true;
//        }
//
//        // parse csv rows into array
//        $json = array();
//        while ($row = fgetcsv($fp,null,",")) {
//            $isCorrectNumberFormat = self::checkRowForValidData($row);
//            if (!$isCorrectNumberFormat){
//                fclose($fp);
//                unlink($fname);
//                throw new Exception('Your data must be boolean, integers, or floating point numbers.<br> Words (except for True/False) are invalid.');
//            }
//            $json[] = array_combine($key, $row);
//        }
//
//        // release file handle
//        fclose($fp);
//
//        // encode array to json
//        if ($doesContainClass && $isCorrectNumberFormat){
//            return $json;
//        } else {
//            unlink($fname);
//            throw new Exception('You must include a column for class labels titled "class" in your dataset.');
//        }
//    }

    public static function checkRowForValidData($row) {
        foreach ($row as $item) {
            if (!is_int($item) && !is_float($item) && !is_bool($item)) {
                if (!(gettype(filter_var($item, FILTER_VALIDATE_INT)) === "integer") &&
                    !(gettype(filter_var($item, FILTER_VALIDATE_FLOAT)) === "float") &&
                    !(gettype(filter_var($item, FILTER_VALIDATE_FLOAT)) === "double") &&
                    !(gettype(filter_var($item, FILTER_VALIDATE_BOOLEAN, FILTER_NULL_ON_FAILURE)) === "boolean")) {
                        return false;
                }
            }
        }
        return true;
    }
}
