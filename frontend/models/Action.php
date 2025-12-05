<?php
require_once __DIR__ . '/../utilities/db.php';
require_once __DIR__ . '/../utilities/UUID.php';


class Action implements JsonSerializable {
    protected $uuid;
    protected $user_uuid;
    protected $report_uuid;
    protected $action;
    protected $time_performed;
    protected $addl_info;

    public function __construct() {
        $this->uuid = UUID::v4();
        $this->time_performed = null;
        $this->report_uuid = null;
        $this->action = null;
        $this->user_uuid = null;
        $this->addl_info = null;
    }

    public static function create($report_uuid, $time_performed, $action, $user_uuid, $addl_info, $action_uuid=null): ?Action {
        if (is_null($report_uuid) || is_null($time_performed) || is_null($action) || is_null($user_uuid))
            throw new Exception('Invalid format.');
        $instance = new self();
        $instance->setReport_uuid($report_uuid);
        $instance->setTime_performed($time_performed);
        $instance->setAction($action);
        $instance->setUser_uuid($user_uuid);
        $instance->setAddl_info($addl_info);
        if (!is_null($action_uuid)) {
            $instance->setUUID($action_uuid);
        }
        return $instance->save();
    }

    public static function delete($uuid): bool {
        if (is_null($uuid))
            throw new Exception('ID not found.');

        $instance = Action::withUUID($uuid);
        if (is_null($instance))
            throw new Exception('Result not found.');
        $instance = new self();
        $status = $instance->deleteFromUUID($uuid);
        return $status;
    }

    public static function all(): array {
        $results = [];
        $query = "SELECT * FROM user_actions";
        $stmt = PostgresDB::run($query);
        while ($row = $stmt->fetch(PDO::FETCH_ASSOC))
            array_push($results, Action::withRow($row));
        return $results;
    }

    public static function withUUID( $uuid ): ?Action {
        try {
            $instance = new self();
            $instance->loadByUUID($uuid);
            return $instance;
        } catch (PDOException $e) {
            return null;
        }
    }

    public static function withReport( $report_id, $user_id, $action ): ?Action {
        try {
            $instance = new self();
            $instance->loadByReport($report_id, $user_id, $action);
            return $instance;
        } catch (PDOException $e) {
            return null;
        }
    }

    public static function withRow( $row ): Action {
        $instance = new self();
        $instance->fill( $row );
        return $instance;
    }

    protected function loadByUUID( $uuid ): void {
        $stmt = PostgresDB::run(
            "SELECT * FROM user_actions WHERE uuid = :uuid",
            ['uuid' => $uuid]
        );
        if ($row = $stmt->fetch(PDO::FETCH_ASSOC))
            $this->fill( $row );
        else
            throw new PDOException("Action UUID [{$uuid}] not found");
    }

    protected function loadByReport( $report_id, $user_id, $action ): void {
        $stmt = PostgresDB::run(
            "SELECT * FROM user_actions WHERE report_uuid = :report_id AND user_uuid = :user_id AND action_performed = :action",
            ['report_id' => $report_id, 'user_id' => $user_id, 'action' => $action]
        );
        if ($row = $stmt->fetch(PDO::FETCH_ASSOC))
            $this->fill( $row );
        else
            throw new PDOException("Action not found");
    }

    public static function loadByDate( $date): array {
        if (is_null($date) || empty($date))
            throw new Exception('No date provided.');
        $stmt = PostgresDB::run("SELECT * FROM user_actions WHERE DATE(time_performed) = :date AND action_performed='Submitted training job'",
            ['date' => $date]);
        $results = [];
        while ($row = $stmt->fetch(PDO::FETCH_ASSOC))
            array_push($results, Action::withRow($row));
        return $results;
    }

    public static function loadSinceDate( $date): array {
        if (is_null($date) || empty($date))
            throw new Exception('No date provided.');
        $stmt = PostgresDB::run("SELECT * FROM user_actions WHERE time_performed > :date",
            ['date' => $date]);
        $results = [];
        while ($row = $stmt->fetch(PDO::FETCH_ASSOC))
            array_push($results, Action::withRow($row));
        return $results;
    }


    protected function fill( $row ): void {
        $this->uuid = $row['uuid'];
        $this->user_uuid = $row['user_uuid'];
        $this->time_performed = $row['time_performed'];
        $this->action = $row['action_performed'];
        $this->report_uuid = $row['report_uuid'];
        $this->addl_info = $row['addl_info'];
    }

    protected function save(): ?Action {
        $exists = Action::withUUID($this->getUUID());
        if (is_null($exists)) {
            $insert = "INSERT INTO user_actions (uuid, user_uuid, time_performed, report_uuid, action_performed, addl_info) VALUES (?,?,?,?,?,?)";
            PostgresDB::run($insert, [$this->getUUID(), $this->getUser_uuid(), $this->getTime_performed(), $this->getReport_uuid(),
                $this->getAction(), $this->getAddl_info()]);
        } else {
            $update = "UPDATE user_actions SET user_uuid=?, time_performed=?, report_uuid=?, action_performed=?, addl_info=? WHERE uuid=?";
            PostgresDB::run($update, [$this->getUser_uuid(), $this->getTime_performed(), $this->getReport_uuid(),
                $this->getAction(), $this->getAddl_info(), $this->getUUID()]);
        }
        return Action::withUUID($this->getUUID());
    }

    protected function deleteFromUUID( $uuid ): bool {
        $success = false;
        // delete from table
        $query = "DELETE FROM user_actions WHERE uuid = :uuid";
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

    public function setReport_uuid(string $report_uuid): void {
        $this->report_uuid = $report_uuid;
    }

    public function setTime_performed(string $time_performed): void {
        $this->time_performed = $time_performed;
    }

    public function setAction(string $action): void {
        $this->action = $action;
    }

    public function setUser_uuid(string $user_uuid): void {
        $this->user_uuid = $user_uuid;
    }

    public function setAddl_info(?string $addl_info): void {
        $this->addl_info = $addl_info;
    }

    /////////////
    /* GETTERS */
    /////////////
    public function getUUID(): string {
        return $this->uuid;
    }

    public function getTime_performed(): string {
        return $this->time_performed;
    }

    public function getReport_uuid(): string {
        return $this->report_uuid;
    }

    public function getAction(): string {
        return $this->action;
    }

    public function getUser_uuid(): string {
        return $this->user_uuid;
    }

    public function getAddl_info(): ?string {
        return $this->addl_info;
    }


    /**
     * @return array|mixed
     */
    public function jsonSerialize(): array {
        return [
            'uuid'              => $this->getUUID(),
            'user_uuid'         => $this->getUser_uuid(),
            'time_performed'    => $this->getTime_performed(),
            'report_uuid'       => $this->getReport_uuid(),
            'action'            => $this->getAction(),
            'addl_info'         => $this->getAddl_info()
        ];
    }
}