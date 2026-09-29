// Program.cs — драйвер семантического анализатора (лаба 4).
// Фаза 1: синтаксис (как в syntax-csharp; при ошибках — только они, exit 1).
// Фаза 2: семантика по чистому дереву (SemanticAnalyzer, коды SEM001–SEM011).
// Формат: `файл:строка, кол. [лексика|синтаксис|семантика]: ...`; exit 0 — чисто.
using System;
using System.Collections.Generic;
using System.IO;
using Antlr4.Runtime;
using PicPro.Generated;

namespace PicPro.Semantics
{
    sealed class SyntaxCollector : IAntlrErrorListener<IToken>, IAntlrErrorListener<int>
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

    static class Driver
    {
        public static int Main(string[] args)
        {
            if (args.Length == 0)
            {
                Console.Error.WriteLine("Использование: Semantics <файл.picpro> ...");
                return 2;
            }
            bool failed = false;
            foreach (string path in args)
            {
                string code;
                try
                {
                    code = File.ReadAllText(path);
                }
                catch (IOException e)
                {
                    Console.WriteLine(path + ": не могу прочитать файл (" + e.Message + ")");
                    failed = true;
                    continue;
                }
                // Фаза 1: синтаксис.
                var collector = new SyntaxCollector();
                var lexer = new PicProLexer(CharStreams.fromString(code));
                lexer.RemoveErrorListeners();
                lexer.AddErrorListener(collector);
                var parser = new PicProParser(new CommonTokenStream(lexer));
                parser.RemoveErrorListeners();
                parser.AddErrorListener(collector);
                var tree = parser.program();
                if (collector.Errors.Count > 0)
                {
                    failed = true;
                    Console.WriteLine(path + ": синтаксических ошибок: " + collector.Errors.Count);
                    foreach (string err in collector.Errors)
                        Console.WriteLine("  " + path + ":" + err);
                    continue;
                }
                // Фаза 2: семантика.
                var analyzer = new SemanticAnalyzer();
                analyzer.Analyze(tree);
                if (analyzer.Errors.Count == 0)
                    Console.WriteLine(path + ": OK (ошибок нет)");
                else
                {
                    failed = true;
                    Console.WriteLine(path + ": семантических ошибок: " + analyzer.Errors.Count);
                    foreach (var err in analyzer.Errors)
                        Console.WriteLine("  " + path + ":" + err.ToString());
                }
            }
            return failed ? 1 : 0;
        }
    }
}
