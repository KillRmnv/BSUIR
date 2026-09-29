// Types.cs — типы PicPro и таблица встроенных функций (лаба 4).
// Правила неявного приведения — строго по docs/lang.md:
// int→color (серый), int→float (расширение), float→int (усечение),
// *→string только в конкатенации через + и в print().
using System.Collections.Generic;

namespace PicPro.Semantics
{
    // Порядок важен: Unknown = 0 (подавляет каскадные ошибки).
    enum PicProType
    {
        Unknown,
        Int,
        Float,
        Bool,
        String,
        Image,
        Pixel,
        Color,
        Void,
        // Служебный: значение-поток (только .count() как выражение имеет тип Int).
        Stream
    }

    static class TypeUtil
    {
        public static bool IsNumeric(PicProType t)
        {
            return t == PicProType.Int || t == PicProType.Float;
        }

        public static PicProType UnifyNumeric(PicProType a, PicProType b)
        {
            if (a == PicProType.Float || b == PicProType.Float) return PicProType.Float;
            return PicProType.Int;
        }

        // Неявное приведение в присваивании/return/аргументах (кроме +/print).
        public static bool IsAssignable(PicProType from, PicProType to)
        {
            if (from == PicProType.Unknown || to == PicProType.Unknown) return true;
            if (from == to) return true;
            if (from == PicProType.Int && to == PicProType.Float) return true;   // расширение
            if (from == PicProType.Float && to == PicProType.Int) return true;   // усечение
            if (from == PicProType.Int && to == PicProType.Color) return true;   // серый
            return false;
        }

        public static string Name(PicProType t)
        {
            switch (t)
            {
                case PicProType.Int: return "int";
                case PicProType.Float: return "float";
                case PicProType.Bool: return "bool";
                case PicProType.String: return "string";
                case PicProType.Image: return "image";
                case PicProType.Pixel: return "pixel";
                case PicProType.Color: return "color";
                case PicProType.Void: return "void";
                default: return "?";
            }
        }

        public static PicProType FromTypeName(string kw)
        {
            switch (kw)
            {
                case "int": return PicProType.Int;
                case "float": return PicProType.Float;
                case "bool": return PicProType.Bool;
                case "string": return PicProType.String;
                case "image": return PicProType.Image;
                case "pixel": return PicProType.Pixel;
                case "color": return PicProType.Color;
                default: return PicProType.Unknown;
            }
        }
    }

    // Сигнатура свободной встроенной функции.
    sealed class BuiltinSig
    {
        public readonly PicProType[] Args;   // null = любой один аргумент (print)
        public readonly PicProType Ret;
        public BuiltinSig(PicProType ret, params PicProType[] args) { Ret = ret; Args = args; }
    }

    static class Builtins
    {
        // Свободные функции: load/save/print/read/width/height/sqrt + предикаты.
        // Предикаты isRed/... без аргументов допустимы и вне потока (leniency, см. Analyzer).
        public static readonly Dictionary<string, BuiltinSig> Free =
            new Dictionary<string, BuiltinSig>
            {
                { "load", new BuiltinSig(PicProType.Image, PicProType.String) },
                { "save", new BuiltinSig(PicProType.Void, PicProType.Image, PicProType.String) },
                { "print", new BuiltinSig(PicProType.Void, (PicProType[])null) },
                { "read", new BuiltinSig(PicProType.String) },
                { "width", new BuiltinSig(PicProType.Int, PicProType.Image) },
                { "height", new BuiltinSig(PicProType.Int, PicProType.Image) },
                { "sqrt", new BuiltinSig(PicProType.Float, PicProType.Float) },
                { "isRed", new BuiltinSig(PicProType.Bool) },
                { "isGreen", new BuiltinSig(PicProType.Bool) },
                { "isBlue", new BuiltinSig(PicProType.Bool) },
                { "isBright", new BuiltinSig(PicProType.Bool) },
                { "isDark", new BuiltinSig(PicProType.Bool) },
                { "isContour", new BuiltinSig(PicProType.Bool) },
                { "isColor", new BuiltinSig(PicProType.Bool, PicProType.Color) },
            };

        // Методы image (постфикс img.f(...)); save — методная форма save(img, path).
        public static readonly Dictionary<string, BuiltinSig> ImageMethods =
            new Dictionary<string, BuiltinSig>
            {
                { "resize", new BuiltinSig(PicProType.Image, PicProType.Int, PicProType.Int) },
                { "rotate", new BuiltinSig(PicProType.Image, PicProType.Float) },
                { "crop", new BuiltinSig(PicProType.Image, PicProType.Int, PicProType.Int,
                                                               PicProType.Int, PicProType.Int) },
                { "grayscale", new BuiltinSig(PicProType.Image) },
                { "invert", new BuiltinSig(PicProType.Image) },
                { "blur", new BuiltinSig(PicProType.Image, PicProType.Int) },
                { "save", new BuiltinSig(PicProType.Void, PicProType.String) },
            };
    }
}
