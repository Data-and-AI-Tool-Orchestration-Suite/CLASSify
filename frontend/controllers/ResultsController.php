<?php
include_once MODELS_DIR . 'Results.php';
include_once MODELS_DIR . 'User.php';
include_once MODELS_DIR . 'UserSession.php';

class ResultsController {
    public static function index(User $user){
        require RESULTS_VIEWS_DIR . 'index.php';
    }

    public static function show(User $user, string $uuid) {
        $results = null;
        try{
            $results = Results::withReportUUID($uuid);
        } catch (Exception $e) {
            $results = null;
        }

        if (is_null($results)) {
            $_SESSION['FLASH_ERROR'] = "No filename exists with id '$uuid'";
            header('Location: /result');
        }
        require RESULTS_VIEWS_DIR . 'details.php';
    }

    public static function getImageNames(User $user) {
        $success = false;
        $message = "";
        try {
            if (!isset($_GET['uuid'])) {
                $message = "No file provided.";
            }
            else {
                $uuid = $_GET['uuid'];
                $results = Results::withReportUUID($uuid);
                $user_id = $user->getId();
                if ($user_id == $results->getUser_uuid()) {
                    $file_name = $results->getReportFile();
                    $lastSlashPos = strrpos($file_name, '/');
                    $lastUnderscorePos = strrpos($file_name, '_');
                    $file_name = substr($file_name, $lastSlashPos + 1, $lastUnderscorePos - $lastSlashPos - 1);
                    $files = scandir('./visualizations');
                    $filteredFiles = array_filter($files, function($file) use ($file_name) {
                        return strpos($file, $file_name) !== false;
                    });
                    usort($filteredFiles, function($a, $b) { //Crazy sort function to order images correctly
                        $substring_order = ['ModelMetricHeatmap', 'TrueFalseRates', 'TrainTestCV', 'BestScore'];
                        // Find the index of the substring in each element, or return a high value if not found
                        $index_a = array_reduce($substring_order, function($carry, $substring) use ($substring_order, $a) {
                            return strpos($a, $substring) !== false ? array_search($substring, $substring_order) : $carry;
                        }, PHP_INT_MAX); // If not found, return a high value to push it to the end

                        $index_b = array_reduce($substring_order, function($carry, $substring) use ($substring_order, $b) {
                            return strpos($b, $substring) !== false ? array_search($substring, $substring_order) : $carry;
                        }, PHP_INT_MAX);

                        // Compare the indices
                        return $index_a <=> $index_b;
                    });
                    $success = true;
                    $message = "Files retrieved.";
                } else {
                    $message = 'You do not have permissions to get images';
                }

            }
            if ($success) {
                $ret = array('success' => $success, 'message' => $message, 'files' => $filteredFiles);
            } else {
                $ret = array('success' => $success, 'message' => $message);
            }

            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }

    public static function getOutputLog(User $user) {
        $success = false;
        $message = "";
        try {
            if (!isset($_GET['uuid'])) {
                $message = "No file provided.";
            }
            else {
                $uuid = $_GET['uuid'];
                $results = Results::withReportUUID($uuid);
                $user_id = $user->getId();
                if ($user_id == $results->getUser_uuid()) {
                    $file_name = $results->getReportFile();
                    $file_name = './' . $file_name;
                    $lastUnderscorePos = strrpos($file_name, '_');
                    $file_name = substr($file_name, 0, $lastUnderscorePos);
                    $file_name = $file_name . '_output.txt';
                    if (file_exists($file_name)) {
                        $fileContent = nl2br(file_get_contents($file_name));
                        $success = true;
                        $message = "File retrieved.";
                    }
                    else {
                        $message = $file_name;
                    }
                } else {
                    $message = 'You do not have permissions to view output log';
                }

            }
            if ($success) {
                $ret = array('success' => $success, 'message' => $message, 'file' => $fileContent);
            } else {
                $ret = array('success' => $success, 'message' => $message);
            }

            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));

        } catch (Exception $e) {
            $ret = array('success' => false, 'message' => $e->getMessage());
            echo json_encode((object) array_filter($ret, function($value) { return $value !== null; }));
        }
    }
}