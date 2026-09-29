// SyntaxCheck — синтаксический анализатор PicPro на C# (лаба 3).
// C#-порт YAPIS/syntax/SyntaxCheck.java. Прогоняет .picpro-файлы через ANTLR-парсер,
// сгенерированный из YAPIS/grammar/PicPro.g4 (-Dlanguage=CSharp), собирает ВСЕ
// синтаксические ошибки через свой ErrorListener и печатает их в едином формате
// `файл:строка, кол. [лексика|синтаксис]: <сообщение>`; код возврата != 0, если ошибки есть.
// Корректные примеры лабы 1 обязаны дать ноль ошибок (см. check.sh / check.ps1).
using System;
using System.Collections.Generic;
using System.IO;
using Antlr4.Runtime;
using PicPro.Generated;

namespace PicPro.SyntaxCheck
{
    // Слушатель-накопитель: вместо печати в stderr собирает сообщения в список.
    // Вешается и на лексер (ошибки токенизации), и на парсер (ошибки разбора).
    sealed class ErrorCollector : IAntlrErrorListener<IToken>, IAntlrErrorListener<int>
    {
        public readonly List<string> Errors = new List<string>();

        public void SyntaxError(TextWriter output, IRecognizer recognizer, IToken offendingSymbol,
                                int line, int charPositionInLine, string msg, RecognitionException e)
        {
            string where = (recognizer is PicProParser) ? "синтаксис" : "лексика";
            Errors.Add("строка " + line + ", кол. " + charPositionInLine
                       + " [" + where + "]: " + msg);
        }

        void IAntlrErrorListener<int>.SyntaxError(TextWriter output, IRecognizer recognizer,
                                                    int offendingSymbol, int line,
                                                    int charPositionInLine, string msg,
                                                    RecognitionException e)
        {
            Errors.Add("строка " + line + ", кол. " + charPositionInLine
                       + " [лексика]: " + msg);
        }
    }

    static class Checker
    {
        // Разбор одного файла; возвращает список ошибок (пуст = файл корректен).
        public static List<string> CheckFile(string path)
        {
            string code = File.ReadAllText(path);
            var collector = new ErrorCollector();

            var lexer = new PicProLexer(CharStreams.fromString(code));
            lexer.RemoveErrorListeners();          // убираем стандартный вывод в stderr
            lexer.AddErrorListener(collector);

            var parser = new PicProParser(new CommonTokenStream(lexer));
            parser.RemoveErrorListeners();
            parser.AddErrorListener(collector);
            // BailErrorStrategy не используем специально: нужен СБОР всех ошибок,
            // а не остановка на первой (требование лабы 3 — «выдаёт ошибки»).

            parser.program();                      // стартовое правило грамматики
            return collector.Errors;
        }

        public static int Main(string[] args)
        {
            if (args.Length == 0)
            {
                Console.Error.WriteLine("Использование: SyntaxCheck <файл.picpro> ...");
                return 2;
            }
            bool failed = false;
            foreach (string path in args)
            {
                List<string> errors;
                try
                {
                    errors = CheckFile(path);
                }
                catch (IOException e)
                {
                    Console.WriteLine(path + ": не могу прочитать файл (" + e.Message + ")");
                    failed = true;
                    continue;
                }
                if (errors.Count == 0)
                {
                    Console.WriteLine(path + ": OK (ошибок нет)");
                }
                else
                {
                    failed = true;
                    Console.WriteLine(path + ": найдено ошибок: " + errors.Count);
                    foreach (string err in errors)
                    {
                        Console.WriteLine("  " + path + ":" + err);
                    }
                }
            }
            return failed ? 1 : 0;
        }
    }
}
