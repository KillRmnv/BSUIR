// SemanticAnalyzer.cs — семантический анализатор PicPro (лаба 4).
// Ручной обход типизированных контекстов ANTLR (без visitor): два прохода.
// Проход 1: сигнатуры func (SEM001/SEM002). Проход 2: тела и глобалки (SEM003–SEM011).
// Каталог ошибок — в плане лабы 4. Все проверки сверены с docs/lang.md.
using System.Collections.Generic;
using Antlr4.Runtime;
using PicPro.Generated;

namespace PicPro.Semantics
{
    sealed class SemError
    {
        public int Line, Col;
        public string Code, Msg;
        public override string ToString()
        {
            return "строка " + Line + ", кол. " + Col + " [семантика]: " + Code + ": " + Msg;
        }
    }

    sealed class FuncSymbol
    {
        public string Name;
        public PicProType Ret;
        public readonly List<string> ParamNames = new List<string>();
        public readonly List<PicProType> ParamTypes = new List<PicProType>();
        public PicProParser.FuncDeclContext Decl;
    }

    sealed class SemanticAnalyzer
    {
        public readonly List<SemError> Errors = new List<SemError>();

        readonly Dictionary<string, FuncSymbol> _funcs = new Dictionary<string, FuncSymbol>();
        // Области видимости: [0] — глобалки, [1] — функция, [2+] — лямбды.
        // Блоки { } область НЕ создают (свойство 4=1): varDecl всегда пишет в верхнюю.
        readonly List<Dictionary<string, PicProType>> _scopes = new List<Dictionary<string, PicProType>>();
        // Глубины стека, на которых открыты лямбды (для SEM010).
        readonly List<int> _lambdaBases = new List<int>();
        FuncSymbol _currentFunc;
        int _loopDepth;
        bool _inBranch;    // внутри ветки потока: контекстные x/y/R/G/B читаются как int
        bool _inEpilogue;  // внутри эпилога :: : они же запрещены (SEM009)

        static readonly HashSet<string> CtxVars = new HashSet<string> { "x", "y", "R", "G", "B" };

        // ---------- позиции и отчётность ----------

        static int Line(ParserRuleContext c) { return c.Start.Line; }
        static int Col(ParserRuleContext c) { return c.Start.Column; }

        void Err(ParserRuleContext c, string code, string msg)
        {
            Errors.Add(new SemError { Line = Line(c), Col = Col(c), Code = code, Msg = msg });
        }

        void ErrTok(IToken t, string code, string msg)
        {
            Errors.Add(new SemError { Line = t.Line, Col = t.Column, Code = code, Msg = msg });
        }

        // ---------- области видимости ----------

        // Возвращает тип и индекс области (для SEM010); found=false, если имени нет.
        bool Lookup(string name, out PicProType type, out int scopeIdx)
        {
            for (int i = _scopes.Count - 1; i >= 0; i--)
            {
                if (_scopes[i].TryGetValue(name, out type)) { scopeIdx = i; return true; }
            }
            type = PicProType.Unknown; scopeIdx = -1; return false;
        }

        // Чтение переменной с учётом контекстных имён потока.
        PicProType ReadVar(string name, ParserRuleContext use)
        {
            PicProType t; int idx;
            if (Lookup(name, out t, out idx)) return t;
            if (CtxVars.Contains(name))
            {
                if (_inEpilogue)
                {
                    Err(use, "SEM009", "контекстная переменная '" + name
                        + "' недоступна в эпилоге :: (нет текущего пикселя)");
                    return PicProType.Unknown;
                }
                if (_inBranch) return PicProType.Int;  // R/G/B/x/y текущего пикселя
            }
            Err(use, "SEM003", "необъявленная переменная '" + name + "'");
            return PicProType.Unknown;
        }

        // ---------- вход ----------

        public void Analyze(PicProParser.ProgramContext program)
        {
            _scopes.Add(new Dictionary<string, PicProType>());  // [0] глобалки
            var funcDecls = program.funcDecl();
            // Проход 1: сигнатуры.
            foreach (var f in funcDecls) CollectFunc(f);
            CheckMain(funcDecls, program);
            // Проход 2: глобалки по порядку, затем тела.
            foreach (var g in program.globalDecl()) AnalyzeGlobal(g.varDecl());
            foreach (var f in funcDecls)
            {
                FuncSymbol sym;
                if (_funcs.TryGetValue(f.ID().Symbol.Text, out sym)) AnalyzeFunc(f, sym);
            }
            _scopes.RemoveAt(_scopes.Count - 1);
        }

        void CollectFunc(PicProParser.FuncDeclContext f)
        {
            string name = f.ID().Symbol.Text;
            if (_funcs.ContainsKey(name))
            {
                Err(f, "SEM001", "повторное объявление подпрограммы '" + name
                    + "' (перегрузка отсутствует)");
                return;
            }
            var sym = new FuncSymbol { Name = name, Decl = f };
            sym.Ret = f.VOID() != null ? PicProType.Void : TypeUtil.FromTypeName(f.typeName().GetText());
            if (f.@params() != null)
            {
                var seen = new HashSet<string>();
                foreach (var p in f.@params().param())
                {
                    string pn = p.ID().Symbol.Text;
                    if (!seen.Add(pn))
                        Err(p, "SEM003", "повторный параметр '" + pn + "' в '" + name + "'");
                    sym.ParamNames.Add(pn);
                    sym.ParamTypes.Add(TypeUtil.FromTypeName(p.typeName().GetText()));
                }
            }
            _funcs[name] = sym;
        }

        void CheckMain(PicProParser.FuncDeclContext[] funcDecls, PicProParser.ProgramContext program)
        {
            bool seenMain = false, hasMain = false;
            foreach (var f in funcDecls)
            {
                if (seenMain)
                    Err(f, "SEM002", "подпрограмма '" + f.ID().Symbol.Text
                        + "' после func void main() (все func — в начале программы)");
                if (f.ID().Symbol.Text == "main")
                {
                    seenMain = true; hasMain = true;
                    if (f.VOID() == null || (f.@params() != null && f.@params().param().Length > 0))
                        Err(f, "SEM002", "точка входа обязана быть 'func void main()'");
                }
            }
            if (!hasMain)
                Errors.Add(new SemError
                {
                    Line = program.Stop.Line, Col = program.Stop.Column,
                    Code = "SEM002", Msg = "нет точки входа func void main()"
                });
        }

        void AnalyzeGlobal(PicProParser.VarDeclContext g)
        {
            PicProType t = TypeOfExpr(g.expr());
            string name = g.ID().Symbol.Text;
            PicProType decl = TypeUtil.FromTypeName(g.typeName().GetText());
            if (!TypeUtil.IsAssignable(t, decl))
                Err(g, "SEM004", "инициализатор '" + name + "': "
                    + TypeUtil.Name(t) + " → " + TypeUtil.Name(decl));
            if (_scopes[0].ContainsKey(name))
                Err(g, "SEM003", "повторное объявление глобалки '" + name + "'");
            else
                _scopes[0][name] = decl;
        }

        void AnalyzeFunc(PicProParser.FuncDeclContext f, FuncSymbol sym)
        {
            _currentFunc = sym;
            _scopes.Add(new Dictionary<string, PicProType>());  // [1] функция
            for (int i = 0; i < sym.ParamNames.Count; i++)
                _scopes[_scopes.Count - 1][sym.ParamNames[i]] = sym.ParamTypes[i];
            bool returns = AnalyzeBlock(f.block());
            if (sym.Ret != PicProType.Void && !returns)
                Err(f, "SEM011", "не все пути '" + sym.Name + "' возвращают значение");
            _scopes.RemoveAt(_scopes.Count - 1);
            _currentFunc = null;
        }

        // ---------- стейтменты; возвращает true, если блок всегда завершается return ----------

        bool AnalyzeBlock(PicProParser.BlockContext b)
        {
            var stmts = b.statement();
            bool ret = false;
            foreach (var s in stmts) ret = AnalyzeStatement(s);
            return stmts.Length > 0 && ret;
        }

        bool AnalyzeStatement(PicProParser.StatementContext s)
        {
            if (s.varDecl() != null) { AnalyzeVarDecl(s.varDecl()); return false; }
            if (s.assignment() != null) { AnalyzeAssignment(s.assignment()); return false; }
            if (s.ifStmt() != null) return AnalyzeIf(s.ifStmt());
            if (s.switchStmt() != null) { AnalyzeSwitch(s.switchStmt()); return false; }
            if (s.whileStmt() != null)
            {
                ExpectBool(TypeOfExpr(s.whileStmt().expr()), s.whileStmt().expr(), "while");
                _loopDepth++; AnalyzeBlock(s.whileStmt().block()); _loopDepth--;
                return false;
            }
            if (s.untilStmt() != null)
            {
                ExpectBool(TypeOfExpr(s.untilStmt().expr()), s.untilStmt().expr(), "until");
                _loopDepth++; AnalyzeBlock(s.untilStmt().block()); _loopDepth--;
                return false;
            }
            if (s.forStmt() != null)
            {
                var f = s.forStmt();
                AnalyzeVarDecl(f.varDecl());
                ExpectBool(TypeOfExpr(f.expr()), f.expr(), "for");
                AnalyzeAssignment(f.assignment());
                _loopDepth++; AnalyzeBlock(f.block()); _loopDepth--;
                return false;
            }
            if (s.BREAK() != null || s.CONTINUE() != null)
            {
                if (_loopDepth == 0)
                    Err(s, "SEM010", "'" + s.GetText() + "' вне цикла");
                return false;
            }
            if (s.returnStmt() != null) return AnalyzeReturn(s.returnStmt());
            // Вызов, поток, прочее выражение как стейтмент.
            TypeOfExpr(s.expr());
            return false;
        }

        void AnalyzeVarDecl(PicProParser.VarDeclContext v)
        {
            PicProType t = TypeOfExpr(v.expr());
            string name = v.ID().Symbol.Text;
            PicProType decl = TypeUtil.FromTypeName(v.typeName().GetText());
            if (t == PicProType.Void)
                Err(v, "SEM006", "void как значение в инициализаторе '" + name + "'");
            else if (!TypeUtil.IsAssignable(t, decl))
                Err(v, "SEM004", "инициализатор '" + name + "': "
                    + TypeUtil.Name(t) + " → " + TypeUtil.Name(decl));
            var top = _scopes[_scopes.Count - 1];
            if (top.ContainsKey(name))
                Err(v, "SEM003", "повторное объявление '" + name + "' в одной функции");
            else
                top[name] = decl;
        }

        void AnalyzeAssignment(PicProParser.AssignmentContext a)
        {
            var target = a.assignTarget();
            PicProType val = TypeOfExpr(a.expr());
            if (target.LBRACK() != null)
            {
                // img[x, y] = v
                string name = target.ID().Symbol.Text;
                PicProType baseT = ReadVar(name, target);
                if (baseT != PicProType.Unknown && baseT != PicProType.Image)
                    Err(target, "SEM007", "индексация не-image '" + name + "'");
                var coords = target.expr();
                foreach (var c in coords)
                {
                    PicProType ct = TypeOfExpr(c);
                    if (ct != PicProType.Int && ct != PicProType.Unknown)
                        Err(c, "SEM007", "координаты img[x, y] — int");
                }
                if (!TypeUtil.IsAssignable(val, PicProType.Color))
                    Err(a, "SEM004", "пикселю img[x, y] нужен color");
                return;
            }
            string vname = target.ID().Symbol.Text;
            PicProType vt; int idx;
            if (!Lookup(vname, out vt, out idx))
            {
                Err(target, "SEM003", "необъявленная переменная '" + vname + "'");
                return;
            }
            if (_lambdaBases.Count > 0 && idx < _lambdaBases[_lambdaBases.Count - 1])
            {
                Err(target, "SEM010", "присваивание внешней переменной '" + vname
                    + "' из лямбды (захват только на чтение)");
                return;
            }
            if (val == PicProType.Void)
            {
                Err(a, "SEM006", "void как значение в присваивании '" + vname + "'");
                return;
            }
            if (!TypeUtil.IsAssignable(val, vt))
                Err(a, "SEM004", "присваивание '" + vname + "': "
                    + TypeUtil.Name(val) + " → " + TypeUtil.Name(vt));
        }

        bool AnalyzeIf(PicProParser.IfStmtContext s)
        {
            ExpectBool(TypeOfExpr(s.expr()), s.expr(), "if");
            bool thenR = AnalyzeBlock(s.block(0));
            if (s.ELSE() == null) return false;
            return thenR && AnalyzeBlock(s.block(1));
        }

        void AnalyzeSwitch(PicProParser.SwitchStmtContext s)
        {
            PicProType sw = TypeOfExpr(s.expr());
            foreach (var c in s.switchCase())
            {
                if (c.CASE() != null)
                {
                    PicProType ct = TypeOfExpr(c.expr());
                    if (!TypeUtil.IsAssignable(ct, sw) && !TypeUtil.IsAssignable(sw, ct))
                        Err(c, "SEM008", "тип case (" + TypeUtil.Name(ct)
                            + ") не совпадает со switch (" + TypeUtil.Name(sw) + ")");
                }
                AnalyzeBlock(c.block());
            }
        }

        bool AnalyzeReturn(PicProParser.ReturnStmtContext r)
        {
            // Внутри лямбды действуют правила лямбды (возврат color), а не объемлющей func.
            if (_lambdaBases.Count > 0)
            {
                if (r.expr() == null)
                {
                    Err(r, "SEM011", "пустой return в лямбде (нужен color)");
                    return true;
                }
                PicProType lt = TypeOfExpr(r.expr());
                if (!TypeUtil.IsAssignable(lt, PicProType.Color))
                    Err(r, "SEM004", "return в лямбде: "
                        + TypeUtil.Name(lt) + " → color");
                return true;
            }
            if (_currentFunc == null) { Err(r, "SEM010", "return вне подпрограммы"); return true; }
            if (r.expr() == null)
            {
                if (_currentFunc.Ret != PicProType.Void)
                    Err(r, "SEM011", "пустой return в '" + _currentFunc.Name + "'");
                return true;
            }
            PicProType t = TypeOfExpr(r.expr());
            if (t == PicProType.Void)
                Err(r, "SEM006", "void как значение в return '" + _currentFunc.Name + "'");
            else if (_currentFunc.Ret == PicProType.Void)
                Err(r, "SEM004", "return со значением в void '" + _currentFunc.Name + "'");
            else if (!TypeUtil.IsAssignable(t, _currentFunc.Ret))
                Err(r, "SEM004", "return в '" + _currentFunc.Name + "': "
                    + TypeUtil.Name(t) + " → " + TypeUtil.Name(_currentFunc.Ret));
            return true;
        }

        void ExpectBool(PicProType t, ParserRuleContext where, string what)
        {
            if (t != PicProType.Bool && t != PicProType.Unknown)
                Err(where, "SEM008", "условие " + what + " — не bool");
        }

        // ---------- выражения ----------

        PicProType TypeOfExpr(PicProParser.ExprContext ctx)
        {
            PicProType t = TypeOfOr(ctx.orExpr());
            if (ctx.ARROW() == null) return t;
            return TypeOfStream(ctx, t);
        }

        PicProType TypeOfOr(PicProParser.OrExprContext ctx)
        {
            var ops = ctx.andExpr();
            PicProType t = TypeOfAnd(ops[0]);
            var toks = ctx.OR();
            for (int i = 1; i < ops.Length; i++)
                t = LogicOp(t, TypeOfAnd(ops[i]), toks[i - 1].Symbol, "||");
            return t;
        }

        PicProType TypeOfAnd(PicProParser.AndExprContext ctx)
        {
            var ops = ctx.eqExpr();
            PicProType t = TypeOfEq(ops[0]);
            var toks = ctx.AND();
            for (int i = 1; i < ops.Length; i++)
                t = LogicOp(t, TypeOfEq(ops[i]), toks[i - 1].Symbol, "&&");
            return t;
        }

        PicProType LogicOp(PicProType a, PicProType b, IToken op, string what)
        {
            if (a == PicProType.Unknown || b == PicProType.Unknown) return PicProType.Unknown;
            if (a != PicProType.Bool || b != PicProType.Bool)
            {
                ErrTok(op, "SEM008", "'" + what + "' требует bool");
                return PicProType.Unknown;
            }
            return PicProType.Bool;
        }

        PicProType TypeOfEq(PicProParser.EqExprContext ctx)
        {
            var ops = ctx.relExpr();
            PicProType t = TypeOfRel(ops[0]);
            var eqs = ctx.EQ(); var neqs = ctx.NEQ();
            int ei = 0, ni = 0;
            for (int i = 1; i < ops.Length; i++)
            {
                // Порядок операторов восстанавливаем по позициям токенов.
                IToken op;
                bool isEq;
                if (ei < eqs.Length && (ni >= neqs.Length
                    || eqs[ei].Symbol.Column < neqs[ni].Symbol.Column))
                { op = eqs[ei++].Symbol; isEq = true; }
                else { op = neqs[ni++].Symbol; isEq = false; }
                PicProType r = TypeOfRel(ops[i]);
                if (t != PicProType.Unknown && r != PicProType.Unknown
                    && !EqComparable(t, r))
                    ErrTok(op, "SEM004", isEq ? "'=='" : "'!='", t, r);
                t = PicProType.Bool;
            }
            return t;
        }

        static bool EqComparable(PicProType a, PicProType b)
        {
            if (a == b) return true;
            if (TypeUtil.IsNumeric(a) && TypeUtil.IsNumeric(b)) return true;
            if (a == PicProType.Int && b == PicProType.Color) return true;
            if (a == PicProType.Color && b == PicProType.Int) return true;
            return false;
        }

        PicProType TypeOfRel(PicProParser.RelExprContext ctx)
        {
            var ops = ctx.addExpr();
            PicProType t = TypeOfAdd(ops[0]);
            // Собираем все операторы сравнения (>, <, >=, <=) в порядке их появления.
            var relOps = new List<IToken>();
            foreach (var ch in ctx.children)
            {
                var tn = ch as Antlr4.Runtime.Tree.ITerminalNode;
                if (tn != null)
                {
                    int type = tn.Symbol.Type;
                    if (type == PicProParser.GT || type == PicProParser.GTE
                        || type == PicProParser.LT || type == PicProParser.LTE)
                        relOps.Add(tn.Symbol);
                }
            }
            for (int i = 1; i < ops.Length; i++)
            {
                IToken op = relOps[i - 1];
                PicProType r = TypeOfAdd(ops[i]);
                if (t != PicProType.Unknown && r != PicProType.Unknown
                    && !(TypeUtil.IsNumeric(t) && TypeUtil.IsNumeric(r)))
                    ErrTok(op, "SEM004", "сравнение", t, r);
                t = PicProType.Bool;
            }
            return t;
        }

        void ErrTok(IToken op, string code, string what, PicProType a, PicProType b)
        {
            ErrTok(op, code, what + ": " + TypeUtil.Name(a) + " и " + TypeUtil.Name(b));
        }

        PicProType TypeOfAdd(PicProParser.AddExprContext ctx)
        {
            var ops = ctx.mulExpr();
            PicProType t = TypeOfMul(ops[0]);
            var ps = ctx.PLUS(); var ms = ctx.MINUS();
            int pi = 0, mi = 0;
            for (int i = 1; i < ops.Length; i++)
            {
                IToken op; bool plus;
                if (pi < ps.Length && (mi >= ms.Length
                    || ps[pi].Symbol.Column < ms[mi].Symbol.Column))
                { op = ps[pi++].Symbol; plus = true; }
                else { op = ms[mi++].Symbol; plus = false; }
                t = ArithOp(t, TypeOfMul(ops[i]), op, plus ? "+" : "-");
            }
            return t;
        }

        PicProType TypeOfMul(PicProParser.MulExprContext ctx)
        {
            var ops = ctx.unaryExpr();
            PicProType t = TypeOfUnary(ops[0]);
            // Операторы *, /, % в порядке следования: восстанавливаем по позициям.
            var muls = ctx.MUL(); var divs = ctx.DIV(); var mods = ctx.MOD();
            int mi = 0, di = 0, oi = 0;
            for (int i = 1; i < ops.Length; i++)
            {
                IToken m = mi < muls.Length ? muls[mi].Symbol : null;
                IToken d = di < divs.Length ? divs[di].Symbol : null;
                IToken o = oi < mods.Length ? mods[oi].Symbol : null;
                IToken op = m;
                if (d != null && (op == null || d.Column < op.Column)) op = d;
                if (o != null && (op == null || o.Column < op.Column)) op = o;
                if (op == m) mi++; else if (op == d) di++; else oi++;
                PicProType r = TypeOfUnary(ops[i]);
                if (op == m) t = ArithOp(t, r, op, "*");
                else if (op == d) t = ArithOp(t, r, op, "/");
                else t = ModOp(t, r, op);
            }
            return t;
        }

        // +, -, *, / (кроме %): числа, color, image, string(+) — по lang.md §1.2.
        PicProType ArithOp(PicProType a, PicProType b, IToken op, string what)
        {
            if (a == PicProType.Unknown || b == PicProType.Unknown) return PicProType.Unknown;
            if (a == PicProType.Pixel || b == PicProType.Pixel)
            {
                ErrTok(op, "SEM007", "'" + what + "': pixel в арифметике не участвует");
                return PicProType.Unknown;
            }
            if (what == "+" && (a == PicProType.String || b == PicProType.String))
                return PicProType.String;  // конкатенация, *→string неявно
            if (a == PicProType.String || b == PicProType.String
                || a == PicProType.Bool || b == PicProType.Bool)
            {
                ErrTok(op, "SEM004", "'" + what + "'", a, b);
                return PicProType.Unknown;
            }
            bool aImg = a == PicProType.Image, bImg = b == PicProType.Image;
            bool aCol = a == PicProType.Color, bCol = b == PicProType.Color;
            bool aNum = TypeUtil.IsNumeric(a), bNum = TypeUtil.IsNumeric(b);
            if (aNum && bNum) return TypeUtil.UnifyNumeric(a, b);
            if (aImg || bImg)
            {
                PicProType other = aImg ? b : a;
                if (other == PicProType.Image || other == PicProType.Color
                    || TypeUtil.IsNumeric(other))
                    return PicProType.Image;  // скаляр — через неявный серый color
                ErrTok(op, "SEM007", "'" + what + "'", a, b);
                return PicProType.Unknown;
            }
            if (aCol && bCol) return PicProType.Color;          // поканально
            if (aCol && bNum) return PicProType.Color;          // color OP скаляр
            if (aNum && bCol)
            {
                if (what == "+" || what == "*") return PicProType.Color;  // коммутативные
                ErrTok(op, "SEM007", "'" + what + "': скаляр слева от color"
                    + " допустим только для + и *");
                return PicProType.Unknown;
            }
            ErrTok(op, "SEM004", "'" + what + "'", a, b);
            return PicProType.Unknown;
        }

        // %: числа + новый color OP int (поканально) — решение 1б к лабе 4.
        PicProType ModOp(PicProType a, PicProType b, IToken op)
        {
            if (a == PicProType.Unknown || b == PicProType.Unknown) return PicProType.Unknown;
            if (TypeUtil.IsNumeric(a) && TypeUtil.IsNumeric(b))
                return TypeUtil.UnifyNumeric(a, b);
            if (a == PicProType.Color && b == PicProType.Int) return PicProType.Color;
            ErrTok(op, "SEM007", "'%': допустим для чисел и color % int", a, b);
            return PicProType.Unknown;
        }

        PicProType TypeOfUnary(PicProParser.UnaryExprContext ctx)
        {
            if (ctx.NOT() != null)
            {
                PicProType t = TypeOfUnary(ctx.unaryExpr());
                if (t != PicProType.Bool && t != PicProType.Unknown)
                    Err(ctx, "SEM008", "'!' требует bool");
                return PicProType.Bool;
            }
            if (ctx.MINUS() != null)
            {
                PicProType t = TypeOfUnary(ctx.unaryExpr());
                if (!TypeUtil.IsNumeric(t) && t != PicProType.Unknown)
                    Err(ctx, "SEM007", "унарный '-' — только для чисел");
                return TypeUtil.IsNumeric(t) ? t : PicProType.Unknown;
            }
            return TypeOfPostfix(ctx.postfixExpr());
        }

        PicProType TypeOfPostfix(PicProParser.PostfixExprContext ctx)
        {
            PicProType t = TypeOfPrimary(ctx.primaryExpr());
            foreach (var s in ctx.postfixSuffix())
            {
                if (s.LBRACK() != null)
                {
                    if (t != PicProType.Image && t != PicProType.Unknown)
                        Err(s, "SEM007", "индексация [x, y] — только для image");
                    var coords = s.expr();
                    foreach (var c in coords)
                    {
                        PicProType ct = TypeOfExpr(c);
                        if (ct != PicProType.Int && ct != PicProType.Unknown)
                            Err(c, "SEM007", "координаты img[x, y] — int");
                    }
                    t = PicProType.Color;
                }
                else if (s.callArgs() != null)
                {
                    t = ImageMethodCall(t, s.ID().Symbol.Text, s.callArgs(), s);
                }
                else
                {
                    t = FieldAccess(t, s.ID().Symbol.Text, s);
                }
            }
            return t;
        }

        PicProType ImageMethodCall(PicProType recv, string name,
            PicProParser.CallArgsContext args, ParserRuleContext use)
        {
            if (recv != PicProType.Image && recv != PicProType.Unknown)
            {
                Err(use, "SEM007", "метод '." + name + "' — только для image");
                foreach (var a in args.expr()) TypeOfExpr(a);
                return PicProType.Unknown;
            }
            if (name == "map")
            {
                var argv = args.expr();
                if (argv.Length != 1 || !IsLambda(argv[0]))
                {
                    Err(use, "SEM005", "map ждёт лямбду (color p) -> {...}");
                    foreach (var a in argv) TypeOfExpr(a);
                    return PicProType.Image;
                }
                CheckLambda(GetLambda(argv[0]), "map", 1);
                return PicProType.Image;
            }
            BuiltinSig sig;
            if (!Builtins.ImageMethods.TryGetValue(name, out sig))
            {
                Err(use, "SEM005", "неизвестный метод '." + name + "'");
                foreach (var a in args.expr()) TypeOfExpr(a);
                return PicProType.Unknown;
            }
            CheckArgList(name, sig.Args, args, use);
            return sig.Ret;
        }

        PicProType FieldAccess(PicProType recv, string field, ParserRuleContext use)
        {
            if (recv == PicProType.Unknown) return PicProType.Unknown;
            if ((field == "R" || field == "G" || field == "B") && recv == PicProType.Color)
                return PicProType.Int;
            if ((field == "x" || field == "y") && recv == PicProType.Pixel)
                return PicProType.Int;
            // Похоже на забытые скобки вызова: .map вместо .map(...).
            if (recv == PicProType.Image)
            {
                BuiltinSig sig;
                if (field == "map" || Builtins.ImageMethods.TryGetValue(field, out sig))
                {
                    Err(use, "SEM005", "метод '." + field + "' требует скобок вызова");
                    return PicProType.Image;
                }
            }
            Err(use, "SEM007", "поле '." + field + "' недоступно для " + TypeUtil.Name(recv));
            return PicProType.Unknown;
        }

        PicProType TypeOfPrimary(PicProParser.PrimaryExprContext ctx)
        {
            if (ctx.INT() != null) return PicProType.Int;
            if (ctx.FLOAT() != null) return PicProType.Float;
            if (ctx.STRING() != null) return PicProType.String;
            if (ctx.TRUE() != null || ctx.FALSE() != null) return PicProType.Bool;
            if (ctx.ctorCall() != null) return TypeOfCtor(ctx.ctorCall());
            if (ctx.tupleLiteral() != null) return TypeOfTuple(ctx.tupleLiteral());
            if (ctx.structLiteral() != null) return TypeOfStruct(ctx.structLiteral());
            if (ctx.lambdaExpr() != null)
            {
                Err(ctx, "SEM004", "лямбда допустима только как аргумент map/blend/subtract");
                return PicProType.Unknown;
            }
            if (ctx.ID() != null)
            {
                string name = ctx.ID().Symbol.Text;
                if (ctx.callArgs() != null) return CallFree(name, ctx.callArgs(), ctx);
                return ReadVar(name, ctx);
            }
            // Группировка (expr).
            return TypeOfExpr(ctx.expr());
        }

        PicProType TypeOfCtor(PicProParser.CtorCallContext ctx)
        {
            var argv = ctx.expr();
            if (argv.Length != 3)
            {
                Err(ctx, "SEM005", "color(R, G, B) ждёт 3 аргумента");
                foreach (var a in argv) TypeOfExpr(a);
                return PicProType.Color;
            }
            foreach (var a in argv)
                if (TypeOfExpr(a) != PicProType.Int)
                    Err(a, "SEM004", "каналы color(R, G, B) — int");
            return PicProType.Color;
        }

        PicProType TypeOfTuple(PicProParser.TupleLiteralContext ctx)
        {
            foreach (var e in ctx.expr())
                if (TypeOfExpr(e) != PicProType.Int)
                    Err(e, "SEM004", "кортеж (R, G, B) — только int-каналы цвета");
            return PicProType.Color;
        }

        PicProType TypeOfStruct(PicProParser.StructLiteralContext ctx)
        {
            var fields = ctx.structField();
            var names = new List<string>();
            foreach (var f in fields)
            {
                names.Add(f.ID().Symbol.Text);
                if (TypeOfExpr(f.expr()) != PicProType.Int)
                    Err(f, "SEM004", "поля структуры — int");
            }
            string shape = string.Join(",", names);
            if (shape == "R,G,B") return PicProType.Color;
            if (shape == "x,y") return PicProType.Pixel;
            Err(ctx, "SEM004", "неизвестная структура {" + shape + "}: ждали {R,G,B} или {x,y}");
            return PicProType.Unknown;
        }

        // Вызов свободной функции (пользовательской или встроенной).
        PicProType CallFree(string name, PicProParser.CallArgsContext args, ParserRuleContext use)
        {
            var argv = args.expr();
            FuncSymbol sym;
            if (_funcs.TryGetValue(name, out sym))
            {
                if (argv.Length != sym.ParamNames.Count)
                {
                    Err(use, "SEM005", "'" + name + "' ждёт "
                        + sym.ParamNames.Count + " аргументов, дано " + argv.Length);
                    foreach (var a in argv) TypeOfExpr(a);
                    return sym.Ret;
                }
                for (int i = 0; i < argv.Length; i++)
                {
                    if (IsLambda(argv[i]))
                    {
                        Err(argv[i], "SEM004", "лямбда в '" + name
                            + "' — только map/blend/subtract принимают лямбды");
                        continue;
                    }
                    PicProType at = TypeOfExpr(argv[i]);
                    if (at == PicProType.Void)
                    {
                        Err(argv[i], "SEM006", "void как значение (аргумент '" + name + "')");
                        continue;
                    }
                    if (!TypeUtil.IsAssignable(at, sym.ParamTypes[i]))
                        Err(argv[i], "SEM005", "аргумент " + (i + 1) + " '" + name + "': "
                            + TypeUtil.Name(at) + " → " + TypeUtil.Name(sym.ParamTypes[i]));
                }
                return sym.Ret;
            }
            // Встроенные: print с любым одним аргументом.
            if (name == "print")
            {
                if (argv.Length != 1)
                    Err(use, "SEM005", "print ждёт 1 аргумент");
                foreach (var a in argv) TypeOfExpr(a);
                return PicProType.Void;
            }
            BuiltinSig sig;
            if (!Builtins.Free.TryGetValue(name, out sig))
            {
                Err(use, "SEM005", "неизвестная функция '" + name + "'");
                foreach (var a in argv) TypeOfExpr(a);
                return PicProType.Unknown;
            }
            CheckArgList(name, sig.Args, args, use);
            return sig.Ret;
        }

        void CheckArgList(string name, PicProType[] expected,
            PicProParser.CallArgsContext args, ParserRuleContext use)
        {
            var argv = args.expr();
            if (argv.Length != expected.Length)
            {
                Err(use, "SEM005", "'" + name + "' ждёт "
                    + expected.Length + " аргументов, дано " + argv.Length);
            }
            for (int i = 0; i < argv.Length && i < expected.Length; i++)
            {
                PicProType need = expected[i];
                if (need == PicProType.Float)
                {
                    PicProType at = TypeOfExpr(argv[i]);  // int→float разрешён
                    if (!TypeUtil.IsNumeric(at) && at != PicProType.Unknown)
                        Err(argv[i], "SEM005", "аргумент " + (i + 1) + " '" + name
                            + "': нужно число");
                }
                else
                {
                    PicProType at = TypeOfExpr(argv[i]);
                    if (!TypeUtil.IsAssignable(at, need))
                        Err(argv[i], "SEM005", "аргумент " + (i + 1) + " '" + name + "': "
                            + TypeUtil.Name(at) + " → " + TypeUtil.Name(need));
                }
            }
        }

        // ---------- лямбды ----------

        // expr — это лямбда (спуск по одноэлементной цепочке к primaryExpr)?
        static bool IsLambda(PicProParser.ExprContext e)
        {
            return GetLambda(e) != null;
        }

        static PicProParser.LambdaExprContext GetLambda(PicProParser.ExprContext e)
        {
            if (e.ARROW() != null) return null;
            var or = e.orExpr();
            if (or.andExpr().Length != 1 || or.OR().Length != 0) return null;
            var and = or.andExpr(0);
            if (and.eqExpr().Length != 1 || and.AND().Length != 0) return null;
            var eq = and.eqExpr(0);
            if (eq.relExpr().Length != 1 || eq.EQ().Length != 0 || eq.NEQ().Length != 0) return null;
            var rel = eq.relExpr(0);
            if (rel.addExpr().Length != 1 || rel.GT().Length != 0 || rel.LT().Length != 0) return null;
            var add = rel.addExpr(0);
            if (add.mulExpr().Length != 1 || add.PLUS().Length != 0 || add.MINUS().Length != 0)
                return null;
            var mul = add.mulExpr(0);
            if (mul.unaryExpr().Length != 1 || mul.MUL().Length != 0
                || mul.DIV().Length != 0 || mul.MOD().Length != 0) return null;
            var un = mul.unaryExpr(0);
            if (un.NOT() != null || un.MINUS() != null) return null;
            var post = un.postfixExpr();
            if (post.postfixSuffix().Length != 0) return null;
            var prim = post.primaryExpr();
            return prim.lambdaExpr();
        }

        // Проверка лямбды: N параметров color, тело всегда возвращает color
        // (AnalyzeBlock даёт точный AlwaysReturns).
        void CheckLambda(PicProParser.LambdaExprContext lam, string where, int arity)
        {
            var paramsCtx = lam.@params();
            var ps = paramsCtx != null ? paramsCtx.param()
                : new PicProParser.ParamContext[0];
            if (ps.Length != arity)
            {
                Err(lam, "SEM005", "лямбда в " + where + " ждёт " + arity
                    + " параметра (color), дано " + ps.Length);
            }
            _scopes.Add(new Dictionary<string, PicProType>());
            _lambdaBases.Add(_scopes.Count - 1);
            var seen = new HashSet<string>();
            foreach (var p in ps)
            {
                string pn = p.ID().Symbol.Text;
                PicProType pt = TypeUtil.FromTypeName(p.typeName().GetText());
                if (pt != PicProType.Color)
                    Err(p, "SEM005", "параметры лямбды в " + where + " — color");
                if (!seen.Add(pn))
                    Err(p, "SEM003", "повторный параметр лямбды '" + pn + "'");
                _scopes[_scopes.Count - 1][pn] = pt;
            }
            bool returns = AnalyzeBlock(lam.block());
            if (!returns)
                Err(lam, "SEM011", "лямбда в " + where + " обязана возвращать color");
            _lambdaBases.RemoveAt(_lambdaBases.Count - 1);
            _scopes.RemoveAt(_scopes.Count - 1);
        }

        // ---------- поток ----------

        // Поток как значение: только одноветочный ... .count(), без эпилога.
        PicProType TypeOfStream(PicProParser.ExprContext ctx, PicProType src)
        {
            if (src == PicProType.Void)
                Err(ctx.orExpr(), "SEM006", "void как источник потока '->'");
            else if (src != PicProType.Image && src != PicProType.Unknown)
                Err(ctx.orExpr(), "SEM004", "источник потока '->' — image");
            bool wasBranch = _inBranch, wasEpi = _inEpilogue;
            _inBranch = true; _inEpilogue = false;
            AnalyzeBranch(ctx.streamBranch(), false);
            bool singleCount = ctx.streamMore().Length == 0 && ctx.streamEpilogue() == null
                && BranchEndsWith(ctx.streamBranch(), "count");
            CheckBranchOrder(ctx);
            foreach (var m in ctx.streamMore()) AnalyzeMore(m);
            if (ctx.streamEpilogue() != null) AnalyzeEpilogue(ctx.streamEpilogue());
            _inBranch = wasBranch; _inEpilogue = wasEpi;
            if (singleCount) return PicProType.Int;
            return PicProType.Stream;  // как стейтмент — норма; как значение проверяет вызывающий
        }

        static bool BranchEndsWith(PicProParser.StreamBranchContext b, string name)
        {
            var items = b.chainItem();
            if (items.Length == 0) return false;
            return ChainName(items[items.Length - 1]) == name;
        }

        static string ChainName(PicProParser.ChainItemContext c)
        {
            var m = c.methodName();
            if (m.ID() != null) return m.ID().Symbol.Text;
            if (m.COLOR() != null) return "color";
            return "break";
        }

        void AnalyzeBranch(PicProParser.StreamBranchContext b, bool isElse)
        {
            if (!isElse) ExpectPredicate(b.predicate());
            var items = b.chainItem();
            for (int i = 0; i < items.Length; i++)
                AnalyzeBranchItem(items[i], i == items.Length - 1);
        }

        void ExpectPredicate(PicProParser.PredicateContext p)
        {
            if (p.expr() == null) return;  // () — безусловная ветка
            ExpectBool(TypeOfExpr(p.expr()), p.expr(), "предикат ветки");
        }

        void AnalyzeBranchItem(PicProParser.ChainItemContext item, bool isLast)
        {
            string name = ChainName(item);
            var argv = item.callArgs() != null ? item.callArgs().expr()
                                              : new PicProParser.ExprContext[0];
            // Терминалы обязаны быть последними в цепочке ветки.
            if (!isLast && (name == "count" || name == "break" || name == "save"))
            {
                Err(item, "SEM009", "терминальный '." + name + "' — только в конце цепочки");
                return;
            }
            switch (name)
            {
                case "invert":
                case "grayscale":
                case "pass":
                case "vignette":
                case "sobel":
                    if (argv.Length != 0)
                        Err(item, "SEM005", "'. " + name + "' без аргументов");
                    else
                        foreach (var a in argv) TypeOfExpr(a);
                    break;
                case "brightness":
                case "blur":
                    if (argv.Length != 1)
                        Err(item, "SEM005", "'. " + name + "' ждёт 1 аргумент");
                    else
                    {
                        PicProType bt = TypeOfExpr(argv[0]);
                        if (!TypeUtil.IsNumeric(bt) && bt != PicProType.Unknown)
                            Err(argv[0], "SEM005", "'. " + name + "': нужен числовой аргумент");
                    }
                    break;
                case "color":
                    if (argv.Length != 1 && argv.Length != 3)
                        Err(item, "SEM005", "'.color' ждёт 1 (серый) или 3 (R, G, B) аргумента");
                    else
                        foreach (var a in argv)
                        {
                            PicProType ct = TypeOfExpr(a);
                            if (!TypeUtil.IsNumeric(ct) && ct != PicProType.Unknown)
                                Err(a, "SEM005", "'.color': каналы — числа");
                        }
                    break;
                case "print":
                    if (argv.Length != 1)
                        Err(item, "SEM005", "'.print' ждёт 1 аргумент");
                    else
                        TypeOfExpr(argv[0]);
                    break;
                case "save":
                    if (argv.Length != 1)
                        Err(item, "SEM005", "'.save' ждёт путь (string)");
                    else
                    {
                        PicProType st = TypeOfExpr(argv[0]);
                        if (st != PicProType.String && st != PicProType.Unknown)
                            Err(argv[0], "SEM005", "'.save': путь — string");
                    }
                    break;
                case "count":
                case "break":
                    if (argv.Length != 0)
                        Err(item, "SEM005", "'. " + name + "' без аргументов");
                    break;
                case "blend":
                case "subtract":
                    AnalyzeBlend(name, item, argv);
                    break;
                default:
                    Err(item, "SEM005", "неизвестный модификатор '." + name + "'");
                    foreach (var a in argv) TypeOfExpr(a);
                    break;
            }
        }

        void AnalyzeBlend(string name, PicProParser.ChainItemContext item,
            PicProParser.ExprContext[] argv)
        {
            if (argv.Length != 2)
            {
                Err(item, "SEM005", "'. " + name + "' ждёт (image, лямбда)");
                foreach (var a in argv) TypeOfExpr(a);
                return;
            }
            PicProType first = TypeOfExpr(argv[0]);
            if (first != PicProType.Image && first != PicProType.Unknown)
                Err(argv[0], "SEM005", "'. " + name + "': первый аргумент — image");
            var lam = GetLambda(argv[1]);
            if (lam == null)
            {
                Err(argv[1], "SEM005", "'. " + name + "': второй аргумент — лямбда");
                TypeOfExpr(argv[1]);
                return;
            }
            CheckLambda(lam, name, 2);
        }

        void AnalyzeMore(PicProParser.StreamMoreContext m)
        {
            // Ветка : (pred) ... или : else ... .
            if (m.ELSE() == null) ExpectPredicate(m.predicate());
            var items = m.chainItem();
            for (int i = 0; i < items.Length; i++)
                AnalyzeBranchItem(items[i], i == items.Length - 1);
        }

        void AnalyzeEpilogue(PicProParser.StreamEpilogueContext e)
        {
            bool wasBranch = _inBranch, wasEpi = _inEpilogue;
            _inBranch = false; _inEpilogue = true;
            // callArgs в эпилоге опционален, поэтому массивы methodName()/callArgs()
            // могут разъехаться: спариваем проходом по детям (имя → следующий callArgs).
            var items = new List<KeyValuePair<PicProParser.MethodNameContext,
                PicProParser.CallArgsContext>>();
            PicProParser.MethodNameContext cur = null;
            foreach (var ch in e.children)
            {
                var m = ch as PicProParser.MethodNameContext;
                if (m != null)
                {
                    if (cur != null) items.Add(new KeyValuePair<PicProParser.MethodNameContext,
                        PicProParser.CallArgsContext>(cur, null));
                    cur = m;
                    continue;
                }
                var ca = ch as PicProParser.CallArgsContext;
                if (ca != null && cur != null)
                {
                    items.Add(new KeyValuePair<PicProParser.MethodNameContext,
                        PicProParser.CallArgsContext>(cur, ca));
                    cur = null;
                }
            }
            if (cur != null) items.Add(new KeyValuePair<PicProParser.MethodNameContext,
                PicProParser.CallArgsContext>(cur, null));
            for (int i = 0; i < items.Count; i++)
            {
                var mctx = items[i].Key;
                string name = mctx.ID() != null ? mctx.ID().Symbol.Text
                    : mctx.COLOR() != null ? "color" : "break";
                var argv = items[i].Value != null ? items[i].Value.expr()
                    : new PicProParser.ExprContext[0];
                AnalyzeEpilogueItem(mctx, name, argv, i == items.Count - 1);
            }
            _inBranch = wasBranch; _inEpilogue = wasEpi;
        }

        void AnalyzeEpilogueItem(PicProParser.MethodNameContext mctx, string name,
            PicProParser.ExprContext[] argv, bool isLast)
        {
            switch (name)
            {
                case "invert":
                case "grayscale":
                case "vignette":
                case "sobel":
                case "pass":
                    if (argv.Length != 0)
                        Err(mctx, "SEM005", "'::" + name + "' без аргументов");
                    break;
                case "brightness":
                case "blur":
                    if (argv.Length != 1)
                        Err(mctx, "SEM005", "'::" + name + "' ждёт 1 аргумент");
                    else
                        TypeOfExpr(argv[0]);
                    break;
                case "color":
                    if (argv.Length != 1 && argv.Length != 3)
                        Err(mctx, "SEM005", "'::color' ждёт 1 или 3 аргумента");
                    else
                        foreach (var a in argv) TypeOfExpr(a);
                    break;
                case "map":
                case "resize":
                case "rotate":
                case "crop":
                    // Whole-image методы п. 1.4 в эпилоге: проверяем легко (считаем аргументы).
                    foreach (var a in argv) TypeOfExpr(a);
                    break;
                case "print":
                case "save":
                    if (argv.Length != 1)
                        Err(mctx, "SEM005", "'::" + name + "' ждёт 1 аргумент");
                    else
                        TypeOfExpr(argv[0]);  // контекстные x/y/R/G/B внутри — SEM009
                    if (!isLast && name == "save")
                        Err(mctx, "SEM009", "'::save' — только в конце эпилога");
                    break;
                case "count":
                case "break":
                    Err(mctx, "SEM009", "'." + name + "' в эпилоге запрещён (только в ветках)");
                    break;
                case "blend":
                case "subtract":
                    Err(mctx, "SEM009", "'. " + name + "' в эпилоге запрещён (только в ветках)");
                    foreach (var a in argv) TypeOfExpr(a);
                    break;
                default:
                    Err(mctx, "SEM005", "неизвестный элемент эпилога '::" + name + "'");
                    foreach (var a in argv) TypeOfExpr(a);
                    break;
            }
        }

        // Проверка порядка веток: : else — единственная и последняя.
        public void CheckBranchOrder(PicProParser.ExprContext ctx)
        {
            var mores = ctx.streamMore();
            bool seenElse = false;
            foreach (var m in mores)
            {
                if (m.ELSE() != null)
                {
                    if (seenElse)
                        Err(m, "SEM009", "повторная ветка ': else' (допустима одна)");
                    seenElse = true;
                }
                else if (seenElse)
                    Err(m, "SEM009", "ветка после ': else' (else — всегда последняя)");
            }
        }
    }
}
