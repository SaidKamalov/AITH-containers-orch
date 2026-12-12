<?php
// Run inside the original Nextcloud Pod, before restoring the PostgreSQL dump.
require '/var/www/html/config/config.php';
$user = $CONFIG['dbuser'];
if ($user === getenv('POSTGRES_USER')) {
    exit(0);
}
if (!preg_match('/^oc_[a-zA-Z0-9_]+$/D', $user)) {
    fwrite(STDERR, "Unexpected Nextcloud database role\n");
    exit(1);
}
try {
    $db = new PDO('pgsql:host=' . getenv('POSTGRES_HOST') . ';dbname=' . getenv('POSTGRES_DB'),
                  getenv('POSTGRES_USER'), getenv('POSTGRES_PASSWORD'));
    $db->exec('CREATE ROLE "' . $user . '" LOGIN PASSWORD ' . $db->quote($CONFIG['dbpassword']));
} catch (Throwable $e) {
    fwrite(STDERR, "Cannot recreate the Nextcloud role\n");
    exit(1);
}
