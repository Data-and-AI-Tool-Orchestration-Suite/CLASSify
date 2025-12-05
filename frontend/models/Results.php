<?php
require_once __DIR__ . '/../utilities/db.php';
require_once __DIR__ . '/../utilities/UUID.php';


class Results implements JsonSerializable {
    protected $uuid;
    protected $dateProcessed;
    protected $reportUUID;
    protected $reportFile;
    protected $resultFile;
    protected $user_uuid;

    public function __construct() {
        $this->uuid = UUID::v4();
        $this->dateProcessed = null;
        $this->reportUUID = null;
        $this->reportFile = null;
        $this->resultFile = null;
        $this->user_uuid = null;
    }

    public static function create($reportUUID, $dateProcessed, $reportFile, $resultFile, $user_uuid): ?Results {
        if (is_null($reportUUID) || is_null($dateProcessed) || is_null($reportFile) || is_null($resultFile) || is_null($user_uuid))
            throw new Exception('Invalid format.');
        $instance = new self();
        $instance->setReportUUID($reportUUID);
        $instance->setDateProcessed($dateProcessed);
        $instance->setReportFile($reportFile);
        $instance->setResultFile($resultFile);
        $instance->setUser_uuid($user_uuid);
        return $instance->save();
    }

    public static function delete($uuid): bool {
        if (is_null($uuid))
            throw new Exception('ID not found.');

        $instance = Results::withUUID($uuid);
        if (is_null($instance))
            throw new Exception('Result not found.');
        $instance = new self();
        $status = $instance->deleteFromUUID($uuid);
        return $status;
    }

    public static function all(): array {
        $results = [];
        $query = "SELECT * FROM results_tenant_view";
        $stmt = PostgresDB::run($query);
        while ($row = $stmt->fetch(PDO::FETCH_LAZY))
            array_push($results, Results::withRow($row));
        return $results;
    }

    public static function countForDatatable(): int {
        $stmt = PostgresDB::run("SELECT count(uuid) FROM results_tenant_view");
        $count = $stmt->fetchColumn();
        return $count;
    }

    public static function countFilteredForDatatable(string $filter): int {
        $query = "SELECT count(uuid) FROM results_tenant_view";
        if (!is_null($filter) && strlen($filter) > 0) {
            $filter = "%{$filter}%";
            $query .= " WHERE (report_file LIKE :filter)";
        }
        $stmt = PostgresDB::prepare($query);
        if (!is_null($filter) && strlen($filter) > 0) {
            $stmt->bindParam('filter', $filter);
        }
        $stmt->execute();
        $count = $stmt->fetchColumn();
        return $count;
    }

    public static function listForDatatable(int $start, int $length, string $order_by, string $order_dir, string $filter): array {
        $reports = [];
        $query = "SELECT * FROM results_tenant_view";
        $prune = '';
        if ($length > 0)
            $prune .= " OFFSET {$start} ROWS FETCH NEXT {$length} ROWS ONLY";
        if (is_null($order_by) || $order_by == '' || $order_by == '0')
            $order_by = 'date_processed';
        if (is_null($order_dir) || $order_dir == '')
            $order_dir = 'desc';
        if (!is_null($filter) && strlen($filter) > 0) {
            $filter = '%' . $filter . '%';
            $query .= " WHERE (report_file LIKE :filter)";
        }
        $query .= " ORDER BY {$order_by} {$order_dir}{$prune}";
        $stmt = PostgresDB::prepare($query);
        if (!is_null($filter) && strlen($filter) > 0) {
            $stmt->bindValue('filter', $filter);
        }
        $stmt->execute();
        while ($row = $stmt->fetch(PDO::FETCH_LAZY))
            array_push($reports, Results::withRow($row));

        return $reports;
    }

    public static function withUUID( $uuid ): ?Results {
        try {
            $instance = new self();
            $instance->loadByUUID($uuid);
            return $instance;
        } catch (PDOException $e) {
            return null;
        }
    }

    public static function withReportUUID( $uuid ): ?Results {
        try {
            $instance = new self();
            $instance->loadByReportUUID($uuid);
            return $instance;
        } catch (PDOException $e) {
            return null;
        }
    }

    public static function withFilename( $filename ): ?Results {
        try {
            $instance = new self();
            $instance->loadByFilename($filename);
            
            return $instance;
        } catch (PDOException $e) {
            return null;
        }
    }

    public static function withRow( $row ): Results {
        $instance = new self();
        $instance->fill( $row );
        return $instance;
    }

    protected function loadByUUID( $uuid ): void {
        $stmt = PostgresDB::run(
            "SELECT * FROM results_tenant_view WHERE uuid = :uuid",
            ['uuid' => $uuid]
        );
        if ($row = $stmt->fetch(PDO::FETCH_LAZY))
            $this->fill( $row );
        else
            throw new PDOException("Result UUID [{$uuid}] not found");
    }

    protected function loadByReportUUID( $reportUUID ): void {
        $stmt = PostgresDB::run(
            "SELECT * FROM results_tenant_view WHERE report_uuid = :report_uuid",
            ['report_uuid' => $reportUUID]
        );
    
        if ($row = $stmt->fetch(PDO::FETCH_LAZY)){
            $this->fill( $row );
        } else {
            throw new PDOException("Results with reportID [{$reportUUID}] not found");
        }
    }

    protected function loadByFilename( $filename ): void {
        $stmt = PostgresDB::run(
            "SELECT * FROM results_tenant_view WHERE report_uuid IN (SELECT report_uuid FROM reports_tenant_view WHERE filename = :filename)",
            ['filename' => $filename]
        );
        if ($row = $stmt->fetch(PDO::FETCH_LAZY))
            $this->fill( $row );
        else
            throw new PDOException("Results filename [{$filename}] not found");
    }


    protected function fill( $row ): void {
        $this->uuid = $row['uuid'];
        $this->user_uuid = $row['user_uuid'];
        $this->dateProcessed = $row['date_processed'];
        $this->reportUUID = $row['report_uuid'];
        $this->reportFile = $row['report_file'];
        $this->resultFile = $row['result_file'];
    }

    protected function save(): ?Results {
        $exists = Results::withReportUUID($this->getReportUUID());
        if (is_null($exists)) {
            $insert = "INSERT INTO Results (uuid, user_uuid, date_processed, report_uuid, report_file, result_file) VALUES (?,?,?,?,?,?)";
            PostgresDB::run($insert, [$this->getUUID(), $this->getUser_uuid(), $this->getDateProcessed(), $this->getReportUUID(), $this->getReportFile(), $this->getResultFile()]);
        } else {
            $update = "UPDATE Results SET user_uuid=?, date_processed=?, report_uuid=?, report_file=?, result_file=? WHERE uuid=?";
            PostgresDB::run($update, [$this->getUser_uuid(), $this->getDateProcessed(), $this->getReportUUID(), $this->getReportFile(), $this->getResultFile(), $this->getUUID()]);
        }

        return Results::withUUID($this->getUUID());
    }

    protected function deleteFromUUID( $uuid ): bool {
        $success = false;
        // delete from table
        $query = "DELETE FROM Results WHERE uuid = :uuid";
        $stmt = PostgresDB::prepare($query);
        $stmt->bindParam('uuid', $uuid);
        
        $stmt->execute();
        if ($stmt->rowCount() > 0)
            $success =  true;

        return $success;
    }

    /////////////
    /* SETTERS */
    /////////////
    public function setUUID(string $uuid): void {
        $this->uuid = $uuid;
    }

    public function setDateProcessed(string $dateProcessed): void {
        $this->dateProcessed = $dateProcessed;
    }

    public function setReportUUID(string $reportUUID): void {
        $this->reportUUID = $reportUUID;
    }

    public function setReportFile(string $reportFile): void {
        $this->reportFile = $reportFile;
    }

    public function setResultFile(string $resultFile): void {
        $this->resultFile = $resultFile;
    }

    public function setUser_uuid(string $user_uuid): void {
        $this->user_uuid = $user_uuid;
    }

    /////////////
    /* GETTERS */
    /////////////
    public function getUUID(): string {
        return $this->uuid;
    }

    public function getDateProcessed(): string {
        return $this->dateProcessed;
    }

    public function getReportUUID(): string {
        return $this->reportUUID;
    }

    public function getReportFile(): string {
        return $this->reportFile;
    }

    public function getShortenedReportFile(): string {
        $reportFile = $this->reportFile;
        $reportFile = ltrim(strstr($reportFile, '/'), '/');
        $underscorePos1 = strrpos($reportFile, '_');
        $underscorePos2 = strrpos(substr($reportFile, 0, $underscorePos1 - 1), '_');
        return substr($reportFile, 0, $underscorePos2 + 1) . substr($reportFile, $underscorePos1 + 1);
    }

    public function getResultFile(): string {
        return $this->resultFile;
    }

    public function getUser_uuid(): string {
        return $this->user_uuid;
    }


    /**
     * @return array|mixed
     */
    public function jsonSerialize(): array {
        return [
            'uuid'              => $this->getUUID(),
            'user_uuid'         => $this->getUser_uuid(),
            'date_processed'    => $this->getDateProcessed(),
            'report_uuid'       => $this->getReportUUID(),
            'report_file'       => $this->getReportFile(),
            'result_file'       => $this->getResultFile()
        ];
    }
}