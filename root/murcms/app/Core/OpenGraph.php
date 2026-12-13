<?php
declare(strict_types=1);

namespace Mur\Core;

if (!defined('MUR_CMS_BOOTSTRAPPED')) {
    http_response_code(403);
    exit('No direct script access allowed.');
}

final class OpenGraph
{
    /** Resolve an explicit web URL or a site-root path, without fetching the image. */
    public static function imageUrl(mixed $value, string $baseUrl): string
    {
        if (!is_string($value)) {
            return '';
        }
        $value = trim($value);
        if ($value === '' || preg_match('~[\x00-\x20\x7f<>"\\\\]~', $value) || str_starts_with($value, '//')) {
            return '';
        }
        // Existing document metadata may use uploads/foo.jpg without a leading slash.
        if (str_starts_with($value, 'uploads/')) {
            $value = '/' . $value;
        }
        if (str_starts_with($value, '/')) {
            $value = rtrim($baseUrl, '/') . $value;
        }
        if (!filter_var($value, FILTER_VALIDATE_URL)) {
            return '';
        }
        $parts = parse_url($value);
        if (!is_array($parts) || !in_array(strtolower($parts['scheme'] ?? ''), ['http', 'https'], true)
            || empty($parts['host']) || isset($parts['user']) || isset($parts['pass']) || isset($parts['fragment'])) {
            return '';
        }
        return $value;
    }

    /** Open Graph uses language_TERRITORY; no country is inferred from a language. */
    public static function locale(mixed $value, ?string $language = null): string
    {
        if (!is_string($value)) {
            return '';
        }
        $value = trim($value);
        return preg_match('/^[a-z]{2}_[A-Z]{2}$/D', $value) === 1
            && ($language === null || str_starts_with($value, $language . '_')) ? $value : '';
    }

    public static function metadata(array $seo, array $site, array $languages, ContentRepository $content,
        string $language, ?Document $document, string $routeType, ?array $pagination = null): array
    {
        if ($routeType === 'not_found') {
            return [];
        }
        $override = $routeType === 'home' ? ($seo['home'][$language]['og_image'] ?? '') : ($document?->meta['og.image'] ?? '');
        $baseUrl = (string) ($site['base_url'] ?? '');
        $image = self::imageUrl($override, $baseUrl) ?: self::imageUrl($seo['open_graph']['image'] ?? '', $baseUrl);
        $locale = self::locale($languages['locales'][$language] ?? '', $language);
        $alternates = [];
        if ($locale !== '' && in_array($routeType, ['home', 'document'], true) && (int) ($pagination['page'] ?? 1) <= 1) {
            foreach ($languages['enabled'] ?? [] as $other) {
                if ($other === $language) {
                    continue;
                }
                $candidate = self::locale($languages['locales'][$other] ?? '', (string) $other);
                if ($candidate === '' || $candidate === $locale || in_array($candidate, $alternates, true)) {
                    continue;
                }
                if ($routeType === 'home' || ($document !== null && $content->findTranslation($document, (string) $other) !== null)) {
                    $alternates[] = $candidate;
                }
            }
        }
        return ['image' => $image, 'locale' => $locale, 'alternate_locales' => $alternates];
    }

    /** Render only new fields, preserving explicit legacy layout.head metadata. */
    public static function render(array $meta, string $head): string
    {
        if (empty($meta['image']) && empty($meta['locale'])) {
            return '';
        }
        $existing = self::headProperties($head);
        $tags = [];
        $tag = static fn (string $property, string $value): string => '<meta property="' . $property . '" content="' . mur_escape($value) . '">';
        // og:image:url is an alias; do not attach legacy structured image fields to a new image.
        $hasImage = false;
        foreach ($existing as $property => $_) {
            if ($property === 'og:image' || str_starts_with($property, 'og:image:')) {
                $hasImage = true;
                break;
            }
        }
        if (!$hasImage && !empty($meta['image'])) {
            $tags[] = $tag('og:image', $meta['image']);
        }
        if (!isset($existing['og:locale']) && !empty($meta['locale'])) {
            $tags[] = $tag('og:locale', $meta['locale']);
            if (!isset($existing['og:locale:alternate'])) {
                foreach ($meta['alternate_locales'] ?? [] as $locale) {
                    $tags[] = $tag('og:locale:alternate', $locale);
                }
            }
        }
        return implode("\n  ", $tags);
    }

    /** Inspect existing HTML head fragments without rewriting them or requiring ext-dom. */
    private static function headProperties(string $head): array
    {
        if (stripos($head, '<meta') === false) {
            return [];
        }
        $properties = [];
        // Match whole tags (including quoted >), skip comments and inactive/raw-text containers.
        $pattern = <<<'REGEX'
~<!--[\s\S]*?(?:-->|\z)|<(script|style|title|textarea|template|noscript)\b(?:"[^"]*"|'[^']*'|[^'">])* >[\s\S]*?(?:</\1\s*>|\z)|<([a-z][a-z0-9:-]*)\b((?:"[^"]*"|'[^']*'|[^'">])*)>~ix
REGEX;
        preg_match_all($pattern, $head, $matches, PREG_SET_ORDER);
        foreach ($matches as $match) {
            if (strtolower($match[2] ?? '') !== 'meta') {
                continue;
            }
            $attributes = [];
            preg_match_all('~([^\s/=<>"\']+)(?:\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+)))?~', $match[3], $pairs, PREG_SET_ORDER | PREG_UNMATCHED_AS_NULL);
            foreach ($pairs as $pair) {
                $attributes[strtolower($pair[1])] ??= html_entity_decode($pair[2] ?? $pair[3] ?? $pair[4] ?? '', ENT_QUOTES | ENT_HTML5, 'UTF-8');
            }
            foreach (['property', 'name'] as $attribute) {
                $property = strtolower(trim($attributes[$attribute] ?? ''));
                if (str_starts_with($property, 'og:')) {
                    $properties[$property] = true;
                }
            }
        }
        return $properties;
    }
}
