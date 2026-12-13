<?php
declare(strict_types=1);

namespace Mur\Core;

if (!defined('MUR_CMS_BOOTSTRAPPED')) {
    http_response_code(403);
    exit('No direct script access allowed.');
}

/** URL policy for resolved public routes, not arbitrary plugin paths. */
final class PublicUrl
{
    public static function requestPath(string $uri): ?string
    {
        // REQUEST_URI is origin-form: // is a path, not a URL authority.
        $path = explode('?', $uri, 2)[0];
        if (!str_starts_with($path, '/') || preg_match('~[\x00-\x20\x7f#\\\\]~', $path) === 1) {
            return null;
        }
        return $path;
    }

    public static function querySuffix(string $uri): string
    {
        $query = explode('?', $uri, 2)[1] ?? '';
        return $query !== '' && preg_match('~[\x00-\x20\x7f#]~', $query) !== 1 ? '?' . $query : '';
    }

    public static function home(string $language): string
    {
        return '/' . $language . '/';
    }

    public static function document(Document $document): string
    {
        return self::home($document->language) . $document->urlPath;
    }

    public static function isCanonicalPath(string $path): bool
    {
        return self::requestPath($path) === $path
            && !str_contains($path, '//')
            && preg_match('~(?:^|/)(?:\.|%2e){1,2}(?:/|$)~i', $path) !== 1;
    }

    public static function withPagination(string $path, ?array $pagination): string
    {
        $page = (int) ($pagination['page'] ?? 1);
        return $page > 1 ? $path . '?page=' . $page : $path;
    }

    /** Redirect only after route resolution. Plugins may veto a conflicting redirect. */
    public static function redirect(string $uri, string $path, Hooks $hooks): bool
    {
        $requested = self::requestPath($uri);
        if ($requested === null || $requested === $path || !self::isCanonicalPath($path)) {
            return false;
        }
        // Only safe methods: do not silently turn a POST into a GET.
        if (!in_array(strtoupper((string) ($_SERVER['REQUEST_METHOD'] ?? 'GET')), ['GET', 'HEAD'], true)) {
            return false;
        }
        $location = $path . self::querySuffix($uri);
        if ($hooks->filter('route.canonical_redirect', true, [
            'request_uri' => $uri,
            'location' => $location,
        ]) !== true) {
            return false;
        }
        header('Location: ' . $location, true, 301);
        return true;
    }
}
