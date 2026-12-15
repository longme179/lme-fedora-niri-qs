// SPDX-License-Identifier: AGPL-3.0-or-later
// Pure JS arithmetic evaluator mirroring scripts/desktop_features.py::calculate
// (recursive descent, zero eval/Function, Python precedence/floor-div/modulo/bounds).
// REL: qml/services/LocalOpsState.qml – in-process fast-path for Launcher calculator.
.pragma library

function format12g(value) {
    if (Object.is(value, -0)) value = 0;
    const raw = value.toPrecision(12);
    if (raw.indexOf("e") >= 0 || raw.indexOf("E") >= 0) {
        const parts = raw.toLowerCase().split("e");
        const mantissa = parts[0].indexOf(".") >= 0 ? parts[0].replace(/\.?0+$/, "") : parts[0];
        const expNum = parseInt(parts[1], 10);
        const sign = expNum >= 0 ? "+" : "-";
        const digits = String(Math.abs(expNum));
        return mantissa + "e" + sign + (digits.length < 2 ? "0" + digits : digits);
    }
    return raw.indexOf(".") >= 0 ? raw.replace(/\.?0+$/, "") : raw;
}

function tokenize(raw) {
    const text = raw.replace(/×/g, "*").replace(/÷/g, "/").replace(/\^/g, "**");
    const tokens = [];
    let i = 0;
    while (i < text.length) {
        const ch = text[i];
        if (/\s/.test(ch)) { i++; continue; }
        if ((ch >= "0" && ch <= "9") || (ch === "." && i + 1 < text.length && text[i + 1] >= "0" && text[i + 1] <= "9")) {
            let start = i;
            let seenDot = false;
            while (i < text.length && ((text[i] >= "0" && text[i] <= "9") || (text[i] === "." && !seenDot))) {
                if (text[i] === ".") seenDot = true;
                i++;
            }
            if (i < text.length && (text[i] === "e" || text[i] === "E")) {
                let j = i + 1;
                if (j < text.length && (text[j] === "+" || text[j] === "-")) j++;
                if (j < text.length && text[j] >= "0" && text[j] <= "9") {
                    i = j;
                    while (i < text.length && text[i] >= "0" && text[i] <= "9") i++;
                }
            }
            const num = Number(text.slice(start, i));
            if (!Number.isFinite(num)) return {error: "Invalid expression"};
            tokens.push({type: "num", value: num});
            continue;
        }
        if (ch === "*" && text[i + 1] === "*") { tokens.push({type: "op", value: "**"}); i += 2; continue; }
        if (ch === "/" && text[i + 1] === "/") { tokens.push({type: "op", value: "//"}); i += 2; continue; }
        if ("+-*/%()".indexOf(ch) >= 0) {
            tokens.push({type: ch === "(" || ch === ")" ? ch : "op", value: ch});
            i++;
            continue;
        }
        return {error: "Only numbers and arithmetic operators are supported"};
    }
    if (!tokens.length) return {error: "Invalid expression"};
    return {tokens: tokens};
}

function evaluate(raw) {
    if (typeof raw !== "string" || raw.length < 1 || raw.length > 160) {
        return {ok: false, error: "Enter a short arithmetic expression"};
    }
    const lex = tokenize(raw);
    if (lex.error) return {ok: false, error: lex.error};
    const tokens = lex.tokens;
    let pos = 0;
    let nodes = 0;

    function checkBound(val) {
        if (typeof val !== "number" || !Number.isFinite(val) || Math.abs(val) > 1e15) {
            throw "Result is outside the supported range";
        }
        return val;
    }

    function bumpNode() {
        nodes++;
        if (nodes > 60) throw "Expression is too complex";
    }

    function peek() { return pos < tokens.length ? tokens[pos] : null; }

    function parseExpr() {
        let left = parseTerm();
        while (peek() && peek().type === "op" && (peek().value === "+" || peek().value === "-")) {
            const op = tokens[pos++].value;
            bumpNode();
            const right = parseTerm();
            left = checkBound(op === "+" ? left + right : left - right);
        }
        return left;
    }

    function parseTerm() {
        let left = parseUnary();
        while (peek() && peek().type === "op" && (peek().value === "*" || peek().value === "/" || peek().value === "//" || peek().value === "%")) {
            const op = tokens[pos++].value;
            bumpNode();
            const right = parseUnary();
            if (op === "*") left = checkBound(left * right);
            else if (op === "/") {
                if (right === 0) throw "Cannot divide by zero or overflow";
                left = checkBound(left / right);
            } else if (op === "//") {
                if (right === 0) throw "Cannot divide by zero or overflow";
                left = checkBound(Math.floor(left / right));
            } else {
                if (right === 0) throw "Cannot divide by zero or overflow";
                const r = left % right;
                left = checkBound((r !== 0 && ((r < 0) !== (right < 0))) ? r + right : r);
            }
        }
        return left;
    }

    function parseUnary() {
        if (peek() && peek().type === "op" && (peek().value === "+" || peek().value === "-")) {
            const op = tokens[pos++].value;
            bumpNode();
            const val = parseUnary();
            return checkBound(op === "-" ? -val : val);
        }
        return parsePower();
    }

    function parsePower() {
        const left = parsePrimary();
        if (peek() && peek().type === "op" && peek().value === "**") {
            pos++;
            bumpNode();
            const right = parseUnary();
            if (Math.abs(right) > 12 || Math.abs(left) > 1e12) throw "Exponent is too large";
            const out = Math.pow(left, right);
            if (!Number.isFinite(out)) throw "Cannot divide by zero or overflow";
            return checkBound(out);
        }
        return left;
    }

    function parsePrimary() {
        const tok = peek();
        if (!tok) throw "Invalid expression";
        if (tok.type === "num") {
            pos++;
            bumpNode();
            return checkBound(tok.value);
        }
        if (tok.type === "(") {
            pos++;
            const val = parseExpr();
            if (!peek() || peek().type !== ")") throw "Invalid expression";
            pos++;
            return val;
        }
        throw "Invalid expression";
    }

    try {
        const result = parseExpr();
        if (pos !== tokens.length) return {ok: false, error: "Invalid expression"};
        return {ok: true, value: format12g(result)};
    } catch (err) {
        return {ok: false, error: String(err)};
    }
}
