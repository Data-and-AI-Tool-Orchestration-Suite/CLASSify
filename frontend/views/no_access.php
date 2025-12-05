<?php
/** @var User $user */
$page = 'no-access';
include_once __DIR__ . '/_header.php';
?>
            <div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-2 mb-3 border-bottom">
                <h1 class="h4">No Access - <span class="text-muted">Contact Administrator</span></h1>
            </div>
            <p style="font-size: 20px;">You do not have access to this site. It is possible your authentication is just expired. Try logging in again.</p>
            <p style="font-size: 20px;">If the issue continues, or you would like to request access to the site, contact the site administrator, <a href="mailto:ai@uky.edu">ai@uky.edu</a>.</p>


<?php
    include_once __DIR__ . '/_footer.php';
