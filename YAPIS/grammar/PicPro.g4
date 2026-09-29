// PicPro.g4 — грамматика языка PicPro (вариант 19), лаба 2.
// Источник истины: docs/lang.md. Проверяется на примерах examples/lang/*.picpro.
// Комбинированная грамматика без экшенов: таргет-независимая, сейчас валидируется
// Java-рантаймом ANTLR 4.13.2, для лабы 5 перегенерируется под C# (см. docs/plan_1.md).
//
// Ключевые решения (отклонения от наивного чтения спеки):
//  1. Точек с запятой нет — терминатор стейтмента NEWLINE. Строки-продолжения,
//     начинающиеся с '.', ':' или '::', относятся к предыдущей цепочке потока
//     (явные NEWLINE* в правилах streamBranch/streamMore/streamEpilogue).
//  2. NEWLINE внутри (...) игнорируются явно в правилах (аргументы, предикаты,
//     кортежи, лямбды через block) — нужно для многострочных лямбд в blend/subtract.
//  3. Структура {R:..,G:..,B:..} и {x:..,y:..} — одно правило structLiteral;
//     различие color vs pixel проверяется семантикой (лаба 4), не грамматикой.
//     По той же причине R/G/B/x/y — обычные ID, не ключевые слова (x,y — имена
//     переменных циклов в примерах).
//  4. Встроенные предикаты (isRed/...) и модификаторы (.invert/.blur/...) — обычные
//     ID в позиции вызова; их допустимость — дело семантики (лаба 4). Терминальность
//     (.count/.break/.save — только в конце) грамматикой не enforced.
//  5. Конфликт '->' (поток vs лямбда) решён контекстом: лямбда '( params ) -> block'
//     допустима только как первичное выражение; от '( expr )' отличается тем, что
//     после '(' идёт ключевое слово типа. Вызов color(R,G,B) в предикатах —
//     явная альтернатива ctorCall, т.к. 'color' — ключевое слово (тип).
//  6. Типы строго по lang.md: int/float/bool/string/image/pixel/color (+void для
//     возвратов). Отдельного синтаксиса char-литералов спека и примеры не дают.

grammar PicPro;

// ==================== ПАРСЕР ====================

// Программа: глобальные объявления и подпрограммы; все func — до func void main()
// (порядок проверяется семантикой, не грамматикой).
program
    : NEWLINE* ((globalDecl | funcDecl) NEWLINE*)* EOF
    ;

// Глобал = объявление с инициализацией (та же форма, что локальное).
globalDecl
    : varDecl
    ;

// func <возврат> <имя>(<параметры>) { <тело> }; параметры — по значению.
funcDecl
    : FUNC (typeName | VOID) ID '(' params? ')' block
    ;

params
    : param (',' param)*
    ;

param
    : typeName ID
    ;

// Блок { }: явный маркер; допускает однострочные { print(x) } и пустые.
block
    : '{' NEWLINE* (statement (NEWLINE+ statement)*)? NEWLINE* '}'
    ;

statement
    : varDecl                 // int w = 800
    | assignment              // j = j + 1 | img[x, y] = c
    | ifStmt
    | switchStmt
    | whileStmt
    | untilStmt
    | forStmt
    | BREAK                   // break
    | CONTINUE                // continue
    | returnStmt
    | expr                    // вызов print/save... или поток -> как стейтмент
    ;

// <тип> <имя> = <выражение>; инициализация обязательна.
varDecl
    : typeName ID '=' expr
    ;

// Одиночное присваивание (свойство 3=1): переменная или пиксель img[x, y].
assignment
    : assignTarget '=' expr
    ;

assignTarget
    : ID
    | ID '[' expr ',' expr ']'
    ;

// if cond { } else { }: без скобок вокруг условия.
ifStmt
    : IF expr block (ELSE block)?
    ;

// switch без проваливания; default — аналог else.
switchStmt
    : SWITCH expr '{' NEWLINE* switchCase (NEWLINE+ switchCase)* NEWLINE* '}'
    ;

switchCase
    : CASE expr ':' block
    | DEFAULT ':' block
    ;

// while — предусловие, until — постусловие.
whileStmt
    : WHILE expr block
    ;

untilStmt
    : UNTIL expr block
    ;

// for init; cond; step { }: заголовок строго в одну строку.
forStmt
    : FOR varDecl ';' expr ';' assignment block
    ;

returnStmt
    : RETURN expr?
    ;

// Поток — самый слабый оператор: источник '->' ветки. Как выражение (int n = src -> ... .count())
// и как стейтмент. Источник — любое выражение (переменная image или load(...)).
expr
    : orExpr (ARROW NEWLINE* streamBranch streamMore* streamEpilogue?)?
    ;

// Первая (обязательная) ветка: (предикат) + цепочка .модификаторов.
streamBranch
    : predicate (NEWLINE* chainItem)*
    ;

// Следующие ветки: : (предикат) ... | : else ... . Строка может начинаться с ':'.
streamMore
    : NEWLINE* COLON (ELSE | predicate) (NEWLINE* chainItem)*
    ;

// Эпилог :: — один раз после прохода: whole-image цепочка. Первый элемент пишется
// БЕЗ точки (::save(...), ::vignette()), продолжения — с точкой (::vignette().save(...)
// или с переносом строки). Строка может начинаться с '::' или с '.'.
streamEpilogue
    : NEWLINE* DCOLON NEWLINE* methodName callArgs? (NEWLINE* DOT methodName callArgs?)*
    ;

// Предикат: () = безусловная ветка (true); выражение над R,G,B,x,y; вызов предиката;
// пользовательская func через color(R,G,B); комбинации через && || !.
predicate
    : '(' NEWLINE* ')'                    // () — для всех пикселей
    | '(' NEWLINE* expr NEWLINE* ')'
    ;

// Элемент цепочки: .имя(аргументы); допустимость имени/позиции — семантика (лаба 4).
chainItem
    : DOT methodName callArgs?
    ;

// Имя в цепочке: обычный ID или ключевые слова, совпавшие с модификаторами:
// 'color' (.color(...) — покраска) и 'break' (.break() — прерывание обхода).
methodName
    : ID
    | COLOR
    | BREAK
    ;

// Стандартная иерархия приоритетов.
orExpr
    : andExpr (OR andExpr)*
    ;

andExpr
    : eqExpr (AND eqExpr)*
    ;

eqExpr
    : relExpr ((EQ | NEQ) relExpr)*
    ;

relExpr
    : addExpr ((GT | LT | GTE | LTE) addExpr)*
    ;

addExpr
    : mulExpr ((PLUS | MINUS) mulExpr)*
    ;

mulExpr
    : unaryExpr ((MUL | DIV | MOD) unaryExpr)*
    ;

unaryExpr
    : (NOT | MINUS) unaryExpr
    | postfixExpr
    ;

// Постфикс: методы .resize()/доступ .R/индексация img[x, y].
postfixExpr
    : primaryExpr postfixSuffix*
    ;

postfixSuffix
    : DOT ID callArgs
    | DOT ID
    | '[' expr ',' expr ']'
    ;

primaryExpr
    : INT
    | FLOAT
    | STRING
    | TRUE
    | FALSE
    | ctorCall                              // color(R, G, B)
    | ID callArgs                           // вызов: load/print/isRed/func...
    | ID                                    // переменная, R/G/B/x/y
    | tupleLiteral                          // (10, 20, 30) — только литерал цвета
    | '(' NEWLINE* expr NEWLINE* ')'        // группировка
    | structLiteral                         // {R:..,G:..,B:..} или {x:..,y:..}
    | lambdaExpr                            // (color p) -> { ... } — только как значение
    ;

// Явный конструктор цвета (форма 4); 'color' — ключевое слово, не ID.
ctorCall
    : COLOR '(' NEWLINE* expr (',' NEWLINE* expr)* NEWLINE* ')'
    ;

// Кортеж (e1,e2,e3): существует только как литерал цвета (нетерминал colorLiteral).
tupleLiteral
    : '(' NEWLINE* expr (',' NEWLINE* expr)+ NEWLINE* ')'
    ;

// Структура: поля R/G/B (color) или x/y (pixel) — см. решение 3 в шапке.
structLiteral
    : '{' NEWLINE* structField (',' NEWLINE* structField)* NEWLINE* '}'
    ;

structField
    : ID ':' expr
    ;

// Лямбда для map/blend/subtract: (тип имя, ...) -> { тело }. Параметры типизированы,
// поэтому от '( expr )' отличается первым токеном (см. решение 5).
lambdaExpr
    : '(' params? ')' ARROW block
    ;

// Аргументы вызова; NEWLINE внутри (...) — для многострочных лямбд.
callArgs
    : '(' NEWLINE* (expr (',' NEWLINE* expr)*)? NEWLINE* ')'
    ;

// Встроенные типы (строго по lang.md).
typeName
    : INT_T
    | FLOAT_T
    | BOOL_T
    | STRING_T
    | IMAGE_T
    | PIXEL_T
    | COLOR
    ;

// ==================== ЛЕКСЕР ====================

// Ключевые слова — до ID (при равной длине побеждает раннее правило).
FUNC: 'func';      VOID: 'void';
IF: 'if';          ELSE: 'else';
SWITCH: 'switch';  CASE: 'case';  DEFAULT: 'default';
WHILE: 'while';    UNTIL: 'until'; FOR: 'for';
BREAK: 'break';    CONTINUE: 'continue';  RETURN: 'return';
TRUE: 'true';      FALSE: 'false';

// Имена типов — тоже ключевые (переменная не может называться 'color' и т.п.).
INT_T: 'int';      FLOAT_T: 'float';  BOOL_T: 'bool';  STRING_T: 'string';
IMAGE_T: 'image';  PIXEL_T: 'pixel';  COLOR: 'color';

// Операторы: составные — раньше простых (при равной длине).
ARROW: '->';       DCOLON: '::';      COLON: ':';
EQ: '==';          ASSIGN: '=';
NEQ: '!=';         NOT: '!';
AND: '&&';         OR: '||';
GTE: '>=';         GT: '>';
LTE: '<=';         LT: '<';
PLUS: '+';         MINUS: '-';        MUL: '*';  DIV: '/';  MOD: '%';
DOT: '.';          COMMA: ',';        SEMI: ';';
LPAREN: '(';       RPAREN: ')';
LBRACE: '{';       RBRACE: '}';
LBRACK: '[';       RBRACK: ']';

// Литералы.
FLOAT: [0-9]+ '.' [0-9]+;
INT: [0-9]+;
STRING: '"' (~["\\\r\n] | '\\' .)* '"';
ID: [a-zA-Z_] [a-zA-Z_0-9]*;

// Комментарии и пробелы пропускаются; перевод строки — значимый токен.
COMMENT: '//' ~[\r\n]* -> skip;
WS: [ \t]+ -> skip;
NEWLINE: '\r'? '\n';
