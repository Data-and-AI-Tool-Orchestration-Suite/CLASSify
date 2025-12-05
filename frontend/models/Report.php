<?php
require_once __DIR__ . '/../utilities/db.php';
require_once __DIR__ . '/../utilities/UUID.php';


class Report implements JsonSerializable {
    protected $uuid;
    protected $filename;
    protected $dateAdded;
    protected $status;
    protected $user_uuid;
    protected $task_id;
    protected $column_changes;
    protected $comments;
    protected $original_filename;

    public function __construct() {
        $this->uuid = UUID::v4();
        $this->filename = null;
        $this->dateAdded = null;
        $this->status = null;
        $this->user_uuid = null;
        $this->task_id = null;
        $this->column_changes = null;
        $this->comments = null;
    }

    public static function create($filename, $date_added, $status, $user_uuid, $column_changes, $original_filename, $task_id): ?Report { //Don't need to include task_id here, it will always be null at this point
        if (is_null($filename) || is_null($date_added) || is_null($status) || is_null($user_uuid))
            throw new Exception('Invalid format.');
        $trimmedfilename = substr($filename, 0, -4);
        $instance = new self();
        $instance->setFilename($filename);
        $instance->setDateAdded($date_added);
        $instance->setStatus($status);
        $instance->setUser_uuid($user_uuid);
        $instance->setColumn_changes($column_changes);
        if (!is_null($task_id)) {
            $instance->setTaskId($task_id);
        }

        if ($original_filename != "")
        {
            $instance->setOriginal_Filename($original_filename);
        }
        else
        {
            $instance->setOriginal_Filename($trimmedfilename . "_o.csv");
        }


        $result = $instance->save();

        return $result;
    }

    public static function delete($uuid): bool {
        if (is_null($uuid))
            throw new Exception('ID not found.');

        $instance = Report::withUUID($uuid);
        if (is_null($instance))
            throw new Exception('Report not found.');
//        if ($instance->getStatus() == 'Processing'){
//            throw new Exception('Cannot delete a report during processing. Please wait until this is finished.');
//        }
        $instance = new self();
        $status = $instance->deleteFromUUID($uuid);
        return $status;
    }

    public static function isPresent($filename, $user_uuid): bool {
        if (is_null($filename) || is_null($user_uuid))
            throw new Exception('You must provide a filename.');

        $query = "SELECT count(uuid) FROM reports_tenant_view WHERE filename = :filename AND user_uuid = :user_uuid";
        $stmt = PostgresDB::prepare($query);
        $stmt->bindParam('filename', $filename);
        $stmt->bindParam('user_uuid', $user_uuid);
        $stmt->execute();
        $count = $stmt->fetchColumn();
        if ($count > 0)
            return true;
        else
            return false;
    }

    public static function updateStatus($uuid, $status): Report {
        if (is_null($uuid))
            throw new Exception('You must provide an uuid to update a report.');
        $instance = Report::withUUID($uuid);
        if (is_null($instance))
            throw new Exception("No report found with id [{$uuid}]");
        $instance->setStatus($status);
        return $instance->save();
    }

    public static function updateTaskId($uuid, $task_id): Report {
        if (is_null($uuid))
            throw new Exception('You must provide an uuid to update a report.');
        $instance = Report::withUUID($uuid);
        if (is_null($instance))
            throw new Exception("No report found with id [{$uuid}]");
        $instance->setTaskId($task_id);
        return $instance->save();
    }

    public static function updateColumn_changes($uuid, $column_changes): Report {
        if (is_null($uuid))
            throw new Exception('You must provide an uuid to update a report.');
        $instance = Report::withUUID($uuid);
        if (is_null($instance))
            throw new Exception("No report found with id [{$uuid}]");
        $instance->setColumn_changes($column_changes);
        return $instance->save();
    }

    public static function updateComments($uuid, $comments): bool {
        try {
            $report = self::withUUID($uuid);
            if ($report === null) return false;
            $report->setComments($comments);
            $report->save();
            return true;
        } catch (Exception $e) {
            error_log(print_r($e, true));
            return false;
        }
    }

    public static function all(): array {
        $reports = [];
        $query = "SELECT * FROM reports_tenant_view";
        $stmt = PostgresDB::run($query);
        while ($row = $stmt->fetch(PDO::FETCH_LAZY))
            array_push($reports, Report::withRow($row));
        return $reports;
    }

    public static function countForDatatable(string $user_uuid): int {
        $query = "SELECT count(uuid) FROM reports_tenant_view WHERE user_uuid = :user_uuid";
        $stmt = PostgresDB::prepare($query);
        if (!is_null($user_uuid) && strlen($user_uuid) > 0) {
            $stmt->bindParam('user_uuid', $user_uuid);
        }
        $stmt->execute();
        $count = $stmt->fetchColumn();
        return $count;
    }

    public static function countFilteredForDatatable(string $filter, string $user_uuid): int {
        $query = "SELECT count(uuid) FROM reports_tenant_view WHERE user_uuid = :user_uuid";
        if (!is_null($filter) && strlen($filter) > 0) {
            $filter = "%{$filter}%";
            $query .= " WHERE (filename LIKE :filter)";
        }
        $stmt = PostgresDB::prepare($query);
        if (!is_null($filter) && strlen($filter) > 0) {
            $stmt->bindParam('filter', $filter);
        }
        if (!is_null($user_uuid) && strlen($user_uuid) > 0) {
            $stmt->bindParam('user_uuid', $user_uuid);
        }
        $stmt->execute();
        $count = $stmt->fetchColumn();
        return $count;
    }

    public static function listForDatatable(int $start, int $length, string $order_by, string $order_dir, string $filter, string $user_uuid): array {
        $reports = [];
        $query = "SELECT * FROM reports_tenant_view WHERE user_uuid = :user_uuid";
        $prune = '';
        if ($length > 0)
            $prune .= " OFFSET {$start} ROWS FETCH NEXT {$length} ROWS ONLY";
        if (is_null($order_by) || $order_by == '' || $order_by == '0')
            $order_by = 'date_added';
        if (is_null($order_dir) || $order_dir == '')
            $order_dir = 'desc';
        if (!is_null($filter) && strlen($filter) > 0) {
            $filter = '%' . $filter . '%';
            $query .= " WHERE (filename LIKE :filter)";
        }
        $query .= " ORDER BY {$order_by} {$order_dir}{$prune}";
        $stmt = PostgresDB::prepare($query);
        if (!is_null($filter) && strlen($filter) > 0) {
            $stmt->bindValue('filter', $filter);
        }
        if (!is_null($user_uuid) && strlen($user_uuid) > 0) {
            $stmt->bindValue('user_uuid', $user_uuid);
        }
        $stmt->execute();
        while ($row = $stmt->fetch(PDO::FETCH_LAZY))
            array_push($reports, Report::withRow($row));

        return $reports;
    }

    public static function withUUID( $uuid ): ?Report {
        try {
            $instance = new self();
            $instance->loadByUUID($uuid);
            return $instance;
        } catch (PDOException $e) {
            return null;
        }
    }

    public static function withFilename( $filename, $user_uuid ): ?Report {
        try {
            $instance = new self();
            $instance->loadByFilename($filename, $user_uuid);
            return $instance;
        } catch (PDOException $e) {
            return null;
        }
    }

    public static function withRow( $row ): Report {
        $instance = new self();
        $instance->fill( $row );
        return $instance;
    }

    public static function determineClassColumn($report_uuid): ?string {
        $instance = new self();
        $class_column = $instance->getClassColumn($report_uuid);
        return $class_column;
    }

    protected function loadByUUID( $uuid ): void {
        $stmt = PostgresDB::run(
            "SELECT * FROM reports_tenant_view WHERE uuid = :uuid",
            ['uuid' => $uuid]
        );
        if ($row = $stmt->fetch(PDO::FETCH_LAZY))
            $this->fill( $row );
        else
            throw new PDOException("Report UUID [{$uuid}] not found");
    }

    protected function loadByFilename( $filename, $user_uuid ): void {
        $stmt = PostgresDB::run(
            "SELECT * FROM reports_tenant_view WHERE filename = :filename AND user_uuid = :user_uuid",
            ['filename' => $filename, 'user_uuid' => $user_uuid]
        );
        if ($row = $stmt->fetch(PDO::FETCH_LAZY))
            $this->fill( $row );
        else
            throw new PDOException("Report Filename [{$filename}] not found");
    }

    protected function getClassColumn( $report_uuid ): ?string {
        $query = "SELECT
                  CASE
                    WHEN jsonb_array_length(column_changes::jsonb) > 0 THEN (
                      SELECT col->>'column'
                      FROM jsonb_array_elements(column_changes::jsonb) AS elem(col)
                      WHERE jsonb_typeof(col -> 'class') IS NOT NULL
                    )
                    ELSE NULL
                  END AS class_column_value
                FROM reports_tenant_view WHERE uuid = :report_uuid";
        $stmt = PostgresDB::prepare($query);
        $stmt->bindParam('report_uuid', $report_uuid);
        try {
            $stmt->execute();
        } catch (PDOException $e) {
            error_log($e->getMessage());
        }
        $stmt->execute();
        if ($row = $stmt->fetch(PDO::FETCH_LAZY)) {
            $class_column = $row['class_column_value'];
            return $class_column;
        }
        else
            throw new PDOException("Report Filename [{$filename}] not found");
    }


    protected function fill( $row ): void {
        $this->uuid = $row['uuid'];
        $this->user_uuid = $row['user_uuid'];
        $this->filename = $row['filename'];
        $this->dateAdded = $row['date_added'];
        $this->status = $row['status'];
        $this->task_id = $row['task_id'];
        $this->column_changes = $row['column_changes'];
        $this->comments = $row['comments'];
        $this->original_filename = $row['original_filename'];
    }

    protected function save(): ?Report {
        $exists = Report::withUUID($this->getUUID());
        if (is_null($exists)) {
            $insert = "INSERT INTO Report (uuid, user_uuid, filename, date_added, status, task_id, column_changes, comments, original_filename) VALUES (?,?,?,?,?,?,?,?,?)";
            PostgresDB::run($insert, [$this->getUUID(), $this->getUser_uuid(), $this->getFilename(), $this->getDateAdded(), $this->getStatus(), $this->getTaskId(), $this->getColumn_changes(), $this->getComments(), $this->getOriginal_Filename()]);
        } else {
            $update = "UPDATE Report SET user_uuid=?, filename=?, date_added=?, status=?, task_id=?, column_changes=?, comments=?, original_filename=? WHERE uuid=?";
            PostgresDB::run($update, [$this->getUser_uuid(), $this->getFilename(), $this->getDateAdded(), $this->getStatus(), $this->getTaskId(), $this->getColumn_changes(), $this->getComments(), $this->getOriginal_Filename(), $this->getUUID()]);
        }
        return Report::withUUID($this->getUUID());
    }
    protected function deleteFromUUID( $uuid ): bool {
        try {
            // delete from table
            $query = "DELETE FROM Report WHERE uuid = :uuid";
            $stmt = PostgresDB::prepare($query);
            $stmt->bindParam('uuid', $uuid);

            $stmt->execute();
            if ($stmt->rowCount() > 0)
                $success =  true;
            else
                $success = false;
        } catch (Exception $e){
            $success = false;
        }
        return $success;
    }

    protected function getNameFromUUID(string $uuid) {
        $stmt = PostgresDB::run(
            "SELECT filename FROM reports_tenant_view WHERE uuid = :uuid",
            ['uuid' => $uuid]
        );

        if ($row = $stmt->fetch(PDO::FETCH_LAZY))
            return $row['filename'];
        else
            throw new PDOException("Report UUID [{$uuid}] not found");
    }

    /////////////
    /* SETTERS */
    /////////////
    public function setUUID(string $uuid): void {
        $this->uuid = $uuid;
    }

    public function setFilename(string $filename): void {
        $this->filename = $filename;
    }
    public function setOriginal_Filename(string $original_filename): void {
        $this->original_filename = $original_filename;
    }

    public function setDateAdded(string $dateAdded): void {
        $this->dateAdded = $dateAdded;
    }

    public function setStatus(string $status): void {
        $this->status = $status;
    }

    public function setUser_uuid(string $user_uuid): void {
        $this->user_uuid = $user_uuid;
    }

    public function setTaskId(string $task_id): void {
        $this->task_id = $task_id;
    }

    public function setColumn_changes(?string $column_changes): void {
        $this->column_changes = $column_changes;
    }

    public function setComments(?string $comments): void {
        $this->comments = $comments;
    }

    /////////////
    /* GETTERS */
    /////////////
    public function getUUID(): string {
        return $this->uuid;
    }

    public function getFilename(): string {
        return $this->filename;
    }

    public function getOriginal_Filename(): string {
        return $this->original_filename ?? '';
    }

    public function getDateAdded(): string {
        return $this->dateAdded;
    }

    public function getStatus(): string {
        return $this->status;
    }

    public function getUser_uuid(): string {
        return $this->user_uuid;
    }

    public function getTaskId(): ?string {
        return $this->task_id;
    }

    public function getColumn_changes(): ?string {
        return $this->column_changes;
    }

    public function getComments(): ?string {
        return $this->comments;
    }


    public function getTenantId() {
        $uuid = $this->getUUID();
        $stmt = PostgresDB::run(
            "SELECT tenant_id FROM report WHERE uuid = :uuid",
            ['uuid' => $uuid]
        );

        if ($row = $stmt->fetch(PDO::FETCH_LAZY))
            return $row['tenant_id'];
        else
            throw new PDOException("Report UUID [{$uuid}] not found");
    }



    /**
     * @return array|mixed
     */
    public function jsonSerialize(): array {
        return [
            'uuid'           => $this->getUUID(),
            'filename'       => $this->getFilename(),
            'dateAdded'      => $this->getDateAdded(),
            'status'         => $this->getStatus(),
            'user_uuid'      => $this->getUser_uuid(),
            'task_id'        => $this->getTaskId(),
            'column_changes' => $this->getColumn_changes(),
            'comments'       => $this->getComments(),
            'original_filename' => $this->getOriginal_Filename(),

        ];
    }
}