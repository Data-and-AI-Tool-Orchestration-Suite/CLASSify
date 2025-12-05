<?php

use JetBrains\PhpStorm\NoReturn;

require_once __DIR__ . '/../utilities/CiLogonProvider.php';
require_once MODELS_DIR . 'User.php';
require_once MODELS_DIR . 'UserSession.php';

class RootController {
    public static function index(User $user): void {
        require VIEWS_DIR . 'home.php';
    }

    public static function no_access(?User $user): void {
        require VIEWS_DIR . 'no_access.php';
    }

    public static function userGuide(User $user) {
        require VIEWS_DIR . 'guide.php';
    }

    public static function unauthorized(): void {
        require VIEWS_DIR . 'unauthorized.php';
    }

    #[NoReturn] public static function login(): void {
        $provider = CiLogonProvider::getProvider();
        $authorizationUrl = $provider->getAuthorizationUrl();
        header('Location: ' . $authorizationUrl);
        die();
    }

    /**
     * @throws Exception
     */
    public static function callback(): void {
        $config = require CONFIG_FILE;
        $cilogonOAuth = CiLogonProvider::getProvider();
        global $rootURL;

        if (!isset($_GET['code']) || !isset($_GET['state'])) {
            // If code or state is missing, redirect to log in
            $authorizationUrl = $cilogonOAuth->getAuthorizationUrl();
            header('Location: ' . $authorizationUrl);
            die();
        }

        $state = $_GET['state'];

        // Validate state
        if (!$cilogonOAuth->validateState($state)) {
            // Invalid state parameter
            // CILogon link likely expired. Send them back to log in
            header('Location: ' . $rootURL . '/login');
            die();
        }

        try{
            $authorizationCode = $_GET['code'];
            $accessToken = $cilogonOAuth->getAccessToken($authorizationCode);
        } catch (Exception $e) {
             // Stale authorization code
             $authorizationUrl = $cilogonOAuth->getAuthorizationUrl();
             header('Location: ' . $authorizationUrl);
             die();
        }

        $info = $cilogonOAuth->getUserInfo();

        $user = User::withId($info['id']);
        if (is_null($user)) {
            $user = User::create($info);
        } else {
            $user = User::updateProfile($user->getId(), $info);
        }
        if (is_null($user)) {
            self::no_access($user);
            die();
        }
        $session = UserSession::create(session_id(), $user, $accessToken);
        if (is_null($session)) {
            self::no_access($user);
            die();
        }
        self::post_login_redirect();
    }

    public static function logout($redirect = null, $logoutWithProvider = true): void {
        UserSession::delete(session_id());
        session_destroy();
        session_start();
        session_regenerate_id();
        $_SESSION['redirect'] = $redirect;
        if ($logoutWithProvider) {
            $cilogon = new CiLogonProvider();
            header('Location: ' . $cilogon->getLogoutUrl());
            die();
        }
    }

    private static function post_login_redirect(): void {
        global $rootURL;
        if (!isset($_SESSION['redirect']))
            header('Location: '.$rootURL.'/');
        else {
            $redirect = $_SESSION['redirect'];
            $_SESSION['redirect'] = null;
            header('Location: ' .$redirect);
        }
        die();
    }

    public static function healthCheck(): void {
        header('Content-Type: application/json');
        echo json_encode(['status' => 'ok']);
        exit;
    }
}