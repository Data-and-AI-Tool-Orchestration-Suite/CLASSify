<?php

include_once MODELS_DIR . 'Action.php';
include_once MODELS_DIR . 'User.php';
$CONFIG = include(CONFIG_FILE);
class ActionsController {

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

    public static function updateActions(User $user) {
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            if (!isset($_POST['action'])) {
                $message = "You must supply an action.";
            } else if (!isset($_POST['report_uuid'])) {
                $message = "You must supply a filename.";
            } else {
                $user_uuid = $user->getId();
                $action = $_POST['action'];
                $report_uuid = $_POST['report_uuid'];
                $report = Report::withUUID($report_uuid);
                if ($user_uuid == $report->getUser_uuid()) {
                    if (isset($_POST['addl_info'])) {
                        $addl_info = $_POST['addl_info'];
                    }
                    else {
                        $addl_info = null;
                    }
                    if (strlen($action) > 255) {
                        $action = substr($action, 0, 255);
                    }
                    $action_result = Action::create($report_uuid, date('Y-m-d H:i:s'), $action, $user_uuid, $addl_info);
                    $success = true;
                } else {
                    $message = 'You do not have permission to update this action';
                }


            }
            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function modifyAction() {
        PostgresDB::resetTenant();
        global $api_key;
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            $receivedAPIkey = ActionsController::getBearerToken();
            if ($receivedAPIkey !== null && hash_equals($api_key, $receivedAPIkey)) {
                if (!isset($_POST['action']) || !isset($_POST['report_uuid']) || !isset($_POST['notes_update']) || !isset($_POST['user_uuid'])) {
                    $message = "You must supply a user uuid, action, report uuid, and notes update.";
                } else {
                    $action_text = $_POST['action'];
                    $report_uuid = $_POST['report_uuid'];
                    $user_uuid = $_POST['user_uuid'];
                    if (strlen($action_text) > 255) {
                        $action_text = substr($action_text, 0, 255);
                    }
                    $report = Report::withUUID($report_uuid);
                    if ($user_uuid == $report->getUser_uuid()) {
                        $action = Action::withReport($report_uuid, $user_uuid, $action_text);
                        $current_notes = $action->getAddl_info();
                        $notes_update = $_POST['notes_update'];
                        $original_notes = json_decode($current_notes, true);
                        $new_notes = json_decode($notes_update, true);
                        $merged_notes = array_merge($original_notes, $new_notes);
                        $merged_json = json_encode($merged_notes);
                        $action_result = Action::create($report_uuid, $action->getTime_performed(), $action_text, $user_uuid, $merged_json, $action->getUUID());
                        $success = true;
                        $message = 'Updated successfully';
                    } else {
                        $message = 'You do not have permission to update this action';
                    }
                }
            }
            else {
                $message = 'Unauthorized API key';
            }

            $ret = array('success' => $success, 'message' => $message);
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function getRecentActions(User $user) {
        header("Content-Type: application/json");
        $success = false;
        $message = "";

        try {
            if (!isset($_GET['starting_date'])) {
                $message = "No starting date provided";
            } else {
                $starting_date = $_GET['starting_date'];
                $actions = Action::loadSinceDate($starting_date);
                if ($actions !== null) {
                    $success = true;
                    $message = 'Query successful';
                } else {
                    $message = 'Query unsuccessful';
                }
            }
            if ($success) {
                $ret = array('success' => $success, 'message' => $message, 'actions' => $actions);
            } else {
                $ret = array('success' => $success, 'message' => $message);
            }

            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }
//    public static function getAllUserData(User $user) {
//        global $CONFIG;
//        header("Content-Type: application/json");
//        if (isset($_POST['api_key']) && ($_POST['api_key'] == $CONFIG['api_key'])) {
//            try {
//                $users = User::listForDatatable(0, -1, 3, 'asc', ''); //Get all users
//                $user_data = [];
//                foreach ($users as $db_user) {
//                    $data_row = $db_user->jsonSerialize();
//                    if (strpos($data_row['id'], 'notloggedin') !== false) { //Determine if user has logged in before
//                        $data_row['logged_in'] = false;
//                    }
//                    else {
//                        $data_row['logged_in'] = true;
//                    }
//                    $limited_data_row = array_intersect_key($data_row, array_flip(['eppn', 'fullname', 'logged_in', 'id'])); //Get certain fields
//                    $user_data[] = $limited_data_row; // new syntax for array_push()
//                }
//                $todays_date = date('Y-m-d');
//                $action_results = Action::loadByDate($todays_date); //Get all training actions from today's date
//                foreach ($user_data as &$db_user) {
//                    $user_id = $db_user['id'];
//                    $user_actions = [];
//                    foreach ($action_results as $action_result) { //Match actions with users
//                        if ($action_result->getUser_uuid() == $user_id) {
//                            $user_actions[] = array_intersect_key($action_result->jsonSerialize(), array_flip(['time_performed', 'report_uuid', 'addl_info']));
//                        }
//                    }
//                    $db_user['submitted_jobs'] = $user_actions;
//                }
//                $ret = array('success' => true, 'message' => 'Successfully retrieved all user data', 'user_data' => $user_data);
//                echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
//            } catch (Exception $e) {
//                $ret = array('success' => false, 'message' => $e->getMessage());
//                echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
//            }
//        }
//        else {
//            $ret = array('success' => false, 'message' => 'Incorrect API key provided');
//            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
//        }
//
//    }

}
