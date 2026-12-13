<?php
declare(strict_types=1);

namespace Mur\Core;

if (!defined('MUR_CMS_BOOTSTRAPPED')) {
    http_response_code(403);
    exit('No direct script access allowed.');
}

/** Public navigation labels; independent of the administration language. */
final class PublicI18n
{
    private const LABELS = [
        'en' => [
            'skip' => 'Skip to content', 'open_menu' => 'Open menu', 'close_menu' => 'Close menu',
            'main_menu' => 'Main menu', 'languages' => 'Languages', 'choose_language' => 'Choose language',
            'switch_language' => 'Switch to %s', 'submenu' => 'Toggle submenu', 'footer_menu' => 'Footer menu',
            'home' => 'Home', 'breadcrumbs' => 'Breadcrumbs',
        ],
        'ru' => [
            'skip' => 'Перейти к содержимому', 'open_menu' => 'Открыть меню', 'close_menu' => 'Закрыть меню',
            'main_menu' => 'Главное меню', 'languages' => 'Языки', 'choose_language' => 'Выбрать язык',
            'switch_language' => 'Переключить язык: %s', 'submenu' => 'Раскрыть или свернуть подменю', 'footer_menu' => 'Меню в подвале',
            'home' => 'Главная', 'breadcrumbs' => 'Хлебные крошки',
        ],
        'ro' => [
            'skip' => 'Sari la conținut', 'open_menu' => 'Deschide meniul', 'close_menu' => 'Închide meniul',
            'main_menu' => 'Meniu principal', 'languages' => 'Limbi', 'choose_language' => 'Alege limba',
            'switch_language' => 'Schimbă limba în %s', 'submenu' => 'Deschide sau închide submeniul', 'footer_menu' => 'Meniu de subsol',
            'home' => 'Acasă', 'breadcrumbs' => 'Traseu de navigare',
        ],
        'uk' => [
            'skip' => 'Перейти до вмісту', 'open_menu' => 'Відкрити меню', 'close_menu' => 'Закрити меню',
            'main_menu' => 'Головне меню', 'languages' => 'Мови', 'choose_language' => 'Вибрати мову',
            'switch_language' => 'Перемкнути мову: %s', 'submenu' => 'Розгорнути або згорнути підменю', 'footer_menu' => 'Меню в нижній частині сайту',
            'home' => 'Головна', 'breadcrumbs' => 'Навігаційний шлях',
        ],
    ];

    public static function text(string $language, string $key): string
    {
        return self::LABELS[$language][$key] ?? self::LABELS['en'][$key] ?? $key;
    }

    public static function languageName(string $language, string $fallback): string
    {
        return ['ru' => 'Русский', 'ro' => 'Română', 'en' => 'English', 'uk' => 'Українська'][$language] ?? $fallback;
    }
}
