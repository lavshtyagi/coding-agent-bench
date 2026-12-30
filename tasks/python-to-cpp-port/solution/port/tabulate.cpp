// C++ port of the python-tabulate command line (MIT, Sergey Astanin and
// contributors). Function names follow the Python source where they match.
#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <iostream>
#include <iterator>
#include <map>
#include <optional>
#include <string>
#include <vector>

using Strings = std::vector<std::string>;
using Widths = std::vector<size_t>;

// --- Text helpers -----------------------------------------------------------

static bool is_space(char c) { return c == ' ' || (c >= '\t' && c <= '\r'); }

static std::string rstrip(std::string s) {
    while (!s.empty() && is_space(s.back())) s.pop_back();
    return s;
}

static std::string lstrip(const std::string& s) {
    size_t i = 0;
    while (i < s.size() && is_space(s[i])) ++i;
    return s.substr(i);
}

static std::string strip(const std::string& s) { return lstrip(rstrip(s)); }

static std::string lower(std::string s) {
    for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

// Length in code points, like len() on a Python str.
static size_t length(const std::string& s) {
    return std::count_if(s.begin(), s.end(), [](char c) { return (c & 0xC0) != 0x80; });
}

static std::string repeat(const std::string& s, size_t n) {
    std::string out;
    while (n--) out += s;
    return out;
}

static std::string join(const Strings& parts, const std::string& sep) {
    std::string out;
    for (size_t i = 0; i < parts.size(); ++i) out += (i ? sep : "") + parts[i];
    return out;
}

static Strings split(const std::string& s, const std::string& sep) {
    Strings out;
    size_t start = 0, pos;
    while ((pos = s.find(sep, start)) != std::string::npos) {
        out.push_back(s.substr(start, pos - start));
        start = pos + sep.size();
    }
    out.push_back(s.substr(start));
    return out;
}

// str.splitlines(): no entry for the text after a final newline.
static Strings splitlines(const std::string& s) {
    Strings out = split(s, "\n");
    if (out.back().empty()) out.pop_back();
    return out;
}

// --- Numbers ----------------------------------------------------------------

static bool digit(const std::string& s, size_t i) {
    return i < s.size() && s[i] >= '0' && s[i] <= '9';
}

// Digits with single underscores between them, as Python allows.
static bool digits(const std::string& s, size_t& i, std::string& out) {
    if (!digit(s, i)) return false;
    while (true) {
        while (digit(s, i)) out += s[i++];
        if (i < s.size() && s[i] == '_' && digit(s, i + 1)) ++i;
        else return true;
    }
}

static bool is_int(const std::string& text) {
    std::string s = strip(text), ignored;
    size_t i = !s.empty() && (s[0] == '+' || s[0] == '-');
    return digits(s, i, ignored) && i == s.size();
}

static std::optional<double> to_float(const std::string& text) {
    std::string s = lower(strip(text)), clean;
    size_t i = 0;
    if (!s.empty() && (s[0] == '+' || s[0] == '-')) clean += s[i++];
    const std::string word = s.substr(i);
    if (word == "inf" || word == "infinity") return clean == "-" ? -INFINITY : INFINITY;
    if (word == "nan") return NAN;
    bool whole = digits(s, i, clean), fraction = false;
    if (i < s.size() && s[i] == '.') {
        clean += s[i++];
        fraction = digits(s, i, clean);
    }
    if (!whole && !fraction) return std::nullopt;
    if (i < s.size() && s[i] == 'e') {
        clean += s[i++];
        if (i < s.size() && (s[i] == '+' || s[i] == '-')) clean += s[i++];
        if (!digits(s, i, clean)) return std::nullopt;
    }
    if (i != s.size()) return std::nullopt;
    return std::strtod(clean.c_str(), nullptr);
}

static bool is_number(const std::string& s) {
    const auto value = to_float(s);
    if (!value) return false;
    if (!std::isinf(*value) && !std::isnan(*value)) return true;
    const std::string low = lower(s);  // Not stripped: " inf" is text.
    return low == "inf" || low == "-inf" || low == "nan";
}

// ^(([+-]?[0-9]{1,3})(?:,([0-9]{3}))*)?(?(1)\.[0-9]*|\.[0-9]+)?$
static bool is_number_with_separators(std::string s) {
    if (!s.empty() && s.back() == '\n') s.pop_back();  // "$" allows this.
    size_t i = !s.empty() && (s[0] == '+' || s[0] == '-');
    size_t first = i;
    while (digit(s, i) && i - first < 3) ++i;
    const bool whole = i > first;
    if (!whole) i = 0;
    while (whole && i < s.size() && s[i] == ',' && digit(s, i + 1) && digit(s, i + 2) &&
           digit(s, i + 3))
        i += 4;
    if (i < s.size() && s[i] == '.' && (whole || digit(s, i + 1))) {
        ++i;
        while (digit(s, i)) ++i;
    }
    return i == s.size();
}

enum Type { NONE, BOOL, INT, FLOAT, STR };

static Type type_of(const std::string& s, bool numparse) {
    if (s.empty()) return NONE;
    if (s == "True" || s == "False") return BOOL;
    if (numparse) {
        const bool separated = is_number_with_separators(s);
        if (is_int(s) || (separated && s.find('.') == std::string::npos)) return INT;
        if (separated || is_number(s)) return FLOAT;
    }
    return STR;
}

static int afterpoint(const std::string& s) {
    if (!is_number(s) && !is_number_with_separators(lstrip(s))) return -1;
    if (is_int(s)) return -1;
    size_t pos = s.rfind('.');
    if (pos == std::string::npos) pos = lower(s).rfind('e');
    return pos == std::string::npos ? -1 : static_cast<int>(length(s) - pos - 1);
}

// format(value, spec) for specs of the form [+][,][.N](e|f|g|%).
static std::string format_float(double value, const std::string& spec) {
    size_t i = 0;
    const bool plus = i < spec.size() && spec[i] == '+' && ++i;
    const bool comma = i < spec.size() && spec[i] == ',' && ++i;
    int precision = 6;
    if (i < spec.size() && spec[i] == '.') precision = std::atoi(spec.c_str() + i + 1);
    char type = spec.back();
    std::string suffix;
    if (type == '%') {
        value *= 100;
        type = 'f';
        suffix = "%";
    }
    std::string body;
    if (std::isnan(value) || std::isinf(value)) {
        body = std::isnan(value) ? "nan" : "inf";
    } else {
        const char pattern[] = {'%', '.', '*', type, 0};
        const int size = std::snprintf(nullptr, 0, pattern, precision, std::fabs(value));
        std::vector<char> buffer(size + 1);
        std::snprintf(buffer.data(), buffer.size(), pattern, precision, std::fabs(value));
        body = buffer.data();
        if (comma) {
            size_t end = 0;
            while (digit(body, end)) ++end;
            for (size_t at = end; at > 3; at -= 3) body.insert(at - 3, ",");
        }
    }
    const bool negative = std::signbit(value) && !std::isnan(value);
    return (negative ? "-" : plus ? "+" : "") + body + suffix;
}

static std::string format_cell(const std::string& s, Type type, const std::string& floatfmt) {
    if (type != FLOAT || s.empty()) return s;
    std::string plain = s;
    plain.erase(std::remove(plain.begin(), plain.end(), ','), plain.end());
    const auto value = to_float(plain);
    return value ? format_float(*value, floatfmt) : s;
}

// --- Alignment --------------------------------------------------------------

static std::string pad(const std::string& s, size_t width, const std::string& align) {
    const size_t n = length(s);
    if (n >= width) return s;
    const size_t extra = width - n;
    if (align == "left") return s + std::string(extra, ' ');
    if (align == "center")
        return std::string(extra / 2, ' ') + s + std::string(extra - extra / 2, ' ');
    return std::string(extra, ' ') + s;  // right, decimal
}

static size_t cell_width(const std::string& s, bool multiline) {
    if (!multiline) return length(s);
    size_t width = 0;
    for (const auto& line : split(s, "\n")) width = std::max(width, length(line));
    return width;
}

static Strings align_column(Strings cells, const std::string& align, size_t minwidth,
                            bool multiline) {
    if (align == "decimal") {
        std::vector<int> decimals;
        for (const auto& c : cells) decimals.push_back(afterpoint(c));
        const int most = *std::max_element(decimals.begin(), decimals.end());
        for (size_t i = 0; i < cells.size(); ++i) cells[i] += std::string(most - decimals[i], ' ');
    } else {
        for (auto& c : cells) c = strip(c);
    }
    size_t width = minwidth;
    for (const auto& c : cells) width = std::max(width, cell_width(c, multiline));
    for (auto& c : cells) {
        if (!multiline) {
            c = pad(c, width, align);
            continue;
        }
        Strings lines = splitlines(c);
        for (auto& line : lines) line = pad(line, width, align);
        c = join(lines, "\n");
    }
    return cells;
}

static std::string align_header(const std::string& h, const std::string& align, size_t width,
                                bool multiline) {
    if (!multiline) return pad(h, width, align);
    Strings lines = split(h, "\n");
    for (auto& line : lines) line = pad(line, width, align);
    return join(lines, "\n");
}

// --- Table formats ----------------------------------------------------------

using LineFn = std::function<std::string(const Widths&, const Strings&)>;
using RowFn = std::function<std::string(const Strings&, const Widths&, const Strings&)>;
using EscapeFn = std::function<std::string(const std::string&)>;

struct Format {
    LineFn above, below_header, between, below;  // An empty function: no line.
    RowFn header, data;
    size_t padding = 0;
    bool hide_above = false, hide_below = false;  // Hidden if there are headers.
    bool multiline = true;
    EscapeFn escape = nullptr;
};

static LineFn line(const std::string& begin, const std::string& fill, const std::string& sep,
                   const std::string& end) {
    return [=](const Widths& widths, const Strings&) {
        Strings cells;
        for (size_t w : widths) cells.push_back(repeat(fill, w));
        return rstrip(begin + join(cells, sep) + end);
    };
}

static LineFn text(const std::string& s) { return line(s, "", "", ""); }

static RowFn row(const std::string& begin, const std::string& sep, const std::string& end) {
    return [=](const Strings& cells, const Widths&, const Strings&) {
        return rstrip(begin + join(cells, sep) + end);
    };
}

static std::string align_at(const Strings& aligns, size_t i) {
    return i < aligns.size() ? aligns[i] : "";
}

static LineFn colon_line(const std::string& edge, const std::string& sep, char fill,
                         bool decimal_is_right) {
    return [=](const Widths& widths, const Strings& aligns) {
        Strings cells;
        for (size_t i = 0; i < widths.size(); ++i) {
            const std::string a = align_at(aligns, i);
            std::string cell(widths[i], fill);
            if (a == "left" || a == "center") cell.front() = ':';
            if (a == "right" || a == "center" || (a == "decimal" && decimal_is_right))
                cell.back() = ':';
            cells.push_back(cell);
        }
        return edge + join(cells, sep) + edge;
    };
}

static std::string escape_with(const std::string& s, const std::map<char, std::string>& rules) {
    std::string out;
    for (char c : s) {
        const auto rule = rules.find(c);
        if (rule == rules.end()) out += c;
        else out += rule->second;
    }
    return out;
}

static RowFn html_row(const std::string& tag, bool escape) {
    return [=](const Strings& cells, const Widths&, const Strings& aligns) {
        static const std::map<char, std::string> rules = {
            {'&', "&amp;"}, {'<', "&lt;"}, {'>', "&gt;"}, {'"', "&quot;"}, {'\'', "&#x27;"}};
        std::string out;
        for (size_t i = 0; i < cells.size(); ++i) {
            const std::string a = align_at(aligns, i);
            out += "<" + tag + " style=\"text-align: " + (a == "decimal" ? "right" : a) + ";\">" +
                   (escape ? escape_with(cells[i], rules) : cells[i]) + "</" + tag + ">";
        }
        out = "<tr>" + rstrip(out) + "</tr>";
        return tag == "th" ? "<table>\n<thead>\n" + out + "\n</thead>\n<tbody>" : out;
    };
}

static LineFn latex_begin(const std::string& environment, const std::string& rule) {
    return [=](const Widths&, const Strings& aligns) {
        std::string columns;
        for (const auto& a : aligns) columns += a == "left" ? 'l' : a == "center" ? 'c' : 'r';
        return "\\begin{" + environment + "}{" + columns + "}\n" + rule;
    };
}

static std::string asciidoc_top(bool header, const Widths& widths, const Strings& aligns) {
    Strings columns;
    for (size_t i = 0; i < std::min(widths.size(), aligns.size()); ++i)
        columns.push_back((aligns[i] == "left" ? "<" : aligns[i] == "center" ? "^" : ">") +
                          std::to_string(widths[i]));
    return "[cols=\"" + join(columns, ",") + "\"" + (header ? ",options=\"header\"" : "") +
           "]\n|====";
}

static Format box(const Strings& c, bool grid) {
    // c: above, below header, between, below (4 parts each), then the edge.
    Format f;
    f.above = line(c[0], c[1], c[2], c[3]);
    f.below_header = line(c[4], c[5], c[6], c[7]);
    if (grid) f.between = line(c[8], c[9], c[10], c[11]);
    f.below = line(c[12], c[13], c[14], c[15]);
    f.header = f.data = row(c[16], c[16], c[16]);
    f.padding = 1;
    return f;
}

static Format latex(const std::string& environment, const std::string& top,
                    const std::string& middle, const std::string& bottom, bool escape) {
    static const std::map<char, std::string> rules = {
        {'&', "\\&"}, {'%', "\\%"}, {'$', "\\$"}, {'#', "\\#"}, {'_', "\\_"}, {'^', "\\^{}"},
        {'{', "\\{"}, {'}', "\\}"}, {'~', "\\textasciitilde{}"}, {'\\', "\\textbackslash{}"},
        {'<', "\\ensuremath{<}"}, {'>', "\\ensuremath{>}"}};
    Format f;
    f.above = latex_begin(environment, top);
    f.below_header = text(middle);
    f.below = text(bottom + "\n\\end{" + environment + "}");
    f.header = f.data = row("", "&", "\\\\");
    f.padding = 1;
    f.multiline = false;
    if (escape) f.escape = [](const std::string& s) { return escape_with(s, rules); };
    return f;
}

static std::map<std::string, Format> table_formats() {
    std::map<std::string, Format> all;
    const std::map<std::string, Strings> boxes = {
        {"", {"+", "-", "+", "+", "+", "=", "+", "+", "+", "-", "+", "+", "+", "-", "+", "+", "|"}},
        {"simple_", {"┌", "─", "┬", "┐", "├", "─", "┼", "┤", "├", "─", "┼", "┤", "└", "─", "┴", "┘", "│"}},
        {"rounded_", {"╭", "─", "┬", "╮", "├", "─", "┼", "┤", "├", "─", "┼", "┤", "╰", "─", "┴", "╯", "│"}},
        {"heavy_", {"┏", "━", "┳", "┓", "┣", "━", "╋", "┫", "┣", "━", "╋", "┫", "┗", "━", "┻", "┛", "┃"}},
        {"mixed_", {"┍", "━", "┯", "┑", "┝", "━", "┿", "┥", "├", "─", "┼", "┤", "┕", "━", "┷", "┙", "│"}},
        {"double_", {"╔", "═", "╦", "╗", "╠", "═", "╬", "╣", "╠", "═", "╬", "╣", "╚", "═", "╩", "╝", "║"}},
        {"fancy_", {"╒", "═", "╤", "╕", "╞", "═", "╪", "╡", "├", "─", "┼", "┤", "╘", "═", "╧", "╛", "│"}},
    };
    for (const auto& [name, characters] : boxes) {
        all[name + "grid"] = box(characters, true);
        all[name + "outline"] = box(characters, false);
    }
    all["colon_grid"] = all["grid"];
    all["colon_grid"].below_header = colon_line("+", "+", '=', false);

    Format f;
    f.header = f.data = row("", "  ", "");
    all["plain"] = f;
    f.above = f.below_header = f.below = line("", "=", "  ", "");
    all["rst"] = f;
    f.above = f.below_header = f.below = line("", "-", "  ", "");
    f.hide_above = f.hide_below = true;
    all["simple"] = f;

    f = Format();
    f.header = f.data = row("", "\t", "");
    f.multiline = false;
    all["tsv"] = f;

    f = Format();
    f.padding = 1;
    f.header = f.data = row("|", "|", "|");
    f.below_header = line("|", "-", "+", "|");
    all["orgtbl"] = f;
    f.above = f.below = line("+", "-", "+", "+");
    all["psql"] = f;
    f.below_header = line("+", "-", "+", "+");
    all["pretty"] = f;

    f = Format();
    f.padding = 1;
    f.header = f.data = row("|", "|", "|");
    f.above = f.below_header = colon_line("|", "|", '-', true);
    f.hide_above = true;
    f.escape = [](const std::string& s) { return escape_with(s, {{'|', "\\|"}}); };
    all["pipe"] = all["github"] = f;

    f = Format();
    f.padding = 1;
    f.header = row("||", "||", "||");
    f.data = row("|", "|", "|");
    all["jira"] = f;

    f = Format();
    f.padding = 1;
    f.header = f.data = row("", "|", "");
    f.below_header = line("", "-", "+", "");
    all["presto"] = f;

    f = Format();
    f.above = text("<table>\n<tbody>");
    f.below = text("</tbody>\n</table>");
    f.hide_above = true;
    f.multiline = false;
    f.header = html_row("th", true);
    f.data = html_row("td", true);
    all["html"] = f;
    f.header = html_row("th", false);
    f.data = html_row("td", false);
    all["unsafehtml"] = f;

    all["latex"] = latex("tabular", "\\hline", "\\hline", "\\hline", true);
    all["latex_raw"] = latex("tabular", "\\hline", "\\hline", "\\hline", false);
    all["latex_booktabs"] = latex("tabular", "\\toprule", "\\midrule", "\\bottomrule", true);
    all["latex_longtable"] = latex("longtable", "\\hline", "\\hline\n\\endhead", "\\hline", true);

    f = Format();
    f.padding = 1;
    f.multiline = false;
    f.hide_above = true;
    f.above = [](const Widths& w, const Strings& a) { return asciidoc_top(false, w, a); };
    f.below = text("|====");
    f.header = [](const Strings& cells, const Widths& w, const Strings& a) {
        return rstrip(asciidoc_top(true, w, a) + "\n|" + join(cells, "|"));
    };
    f.data = [](const Strings& cells, const Widths&, const Strings&) {
        return rstrip("|" + join(cells, "|"));
    };
    all["asciidoc"] = f;
    return all;
}

// --- Building the table -----------------------------------------------------

struct Options {
    std::string headers, format = "simple", floatfmt = "g", separator, reader = "rsv";
    bool has_headers = false, has_separator = false;
    Strings colalign;
};

static void append_row(Strings& lines, const Strings& cells, const Widths& padded,
                       const Strings& aligns, const RowFn& build, size_t padding, bool multiline) {
    const std::string space(padding, ' ');
    const auto with_padding = [&](Strings parts) {
        for (auto& p : parts) p = space + p + space;
        return parts;
    };
    if (!multiline) {
        lines.push_back(build(with_padding(cells), padded, aligns));
        return;
    }
    std::vector<Strings> parts;
    size_t height = 0;
    for (const auto& cell : cells) {
        parts.push_back(splitlines(cell));
        height = std::max(height, parts.back().size());
    }
    for (size_t i = 0; i < height; ++i) {
        Strings current;
        for (size_t c = 0; c < parts.size(); ++c)
            current.push_back(i < parts[c].size() ? parts[c][i]
                                                  : std::string(padded[c] - 2 * padding, ' '));
        lines.push_back(build(with_padding(current), padded, aligns));
    }
}

static std::string tabulate(std::vector<Strings> rows, const Options& options) {
    static const std::map<std::string, Format> formats = table_formats();
    const Format& fmt = formats.at(options.format);
    const bool pretty = options.format == "pretty", colon_grid = options.format == "colon_grid";

    Strings headers;
    if (options.has_headers && options.headers == "firstrow") {
        if (!rows.empty()) {
            headers = rows.front();
            rows.erase(rows.begin());
        }
    } else if (options.has_headers && options.headers == "keys") {
        for (size_t i = 0; !rows.empty() && i < rows.front().size(); ++i)
            headers.push_back(std::to_string(i));
    } else if (options.has_headers) {
        headers = split(options.headers, ",");
    }
    size_t columns = 0;
    for (const auto& r : rows) columns = std::max(columns, r.size());
    if (!headers.empty() && headers.size() < columns)
        headers.insert(headers.begin(), columns - headers.size(), "");

    if (options.format == "rst") {
        const auto fill = [](Strings& r) {
            if (!r.empty() && strip(r[0]).empty()) r[0] = "..";
        };
        fill(headers);
        for (auto& r : rows) fill(r);
    }

    bool multiline = false;
    const auto look = [&](const std::string& s) {
        multiline = multiline || s.find('\n') != std::string::npos;
    };
    for (const auto& h : headers) look(h);
    for (const auto& r : rows)
        for (const auto& c : r) look(c);
    multiline = multiline && fmt.multiline;

    // Columns; short rows are filled with empty cells.
    std::vector<Strings> cols(columns);
    Strings aligns;
    for (size_t c = 0; c < columns; ++c) {
        Type type = BOOL;
        for (const auto& r : rows) {
            cols[c].push_back(c < r.size() ? r[c] : "");
            type = std::max(type, type_of(cols[c].back(), !pretty));
        }
        for (auto& cell : cols[c]) {
            cell = format_cell(cell, type, options.floatfmt);
            if (fmt.escape) cell = fmt.escape(cell);
        }
        aligns.push_back(colon_grid ? "left"
                         : pretty   ? "center"
                         : type == INT || type == FLOAT ? "decimal"
                                                        : "left");
    }
    if (fmt.escape)
        for (auto& h : headers) h = fmt.escape(h);
    for (size_t i = 0; i < std::min(options.colalign.size(), aligns.size()); ++i)
        if (options.colalign[i] != "global") aligns[i] = options.colalign[i];

    Widths widths;
    for (size_t c = 0; c < columns; ++c) {
        const size_t minimum =
            headers.empty() ? 0 : cell_width(headers[c], multiline) + (pretty ? 0 : 2);
        cols[c] = align_column(cols[c], colon_grid ? "left" : aligns[c], minimum, multiline);
        size_t width = minimum;
        for (const auto& cell : cols[c]) width = std::max(width, cell_width(cell, multiline));
        widths.push_back(width);
    }
    Strings header_aligns = aligns;
    if (!headers.empty()) {
        if (cols.empty()) {
            for (const auto& h : headers) widths.push_back(cell_width(h, multiline) + (pretty ? 0 : 2));
            header_aligns.assign(headers.size(), pretty ? "center" : "left");
        }
        if (colon_grid) header_aligns.assign(widths.size(), "left");
        headers.resize(widths.size());
        for (size_t c = 0; c < headers.size(); ++c)
            headers[c] = align_header(headers[c], header_aligns[c], widths[c], multiline);
    }
    if (columns == 0) rows.clear();
    if (headers.empty() && rows.empty()) return "";

    Widths padded;
    for (size_t w : widths) padded.push_back(w + 2 * fmt.padding);
    Strings lines;
    const auto rule = [&](const LineFn& fn) {
        if (fn) lines.push_back(fn(padded, aligns));
    };
    if (!fmt.hide_above || headers.empty()) rule(fmt.above);
    if (!headers.empty()) {
        append_row(lines, headers, padded, header_aligns, fmt.header, fmt.padding, multiline);
        rule(fmt.below_header);
    }
    for (size_t r = 0; r < rows.size(); ++r) {
        Strings cells;
        for (const auto& col : cols) cells.push_back(col[r]);
        if (r) rule(fmt.between);
        append_row(lines, cells, padded, aligns, fmt.data, fmt.padding, multiline);
    }
    if (!fmt.hide_below || headers.empty()) rule(fmt.below);
    return join(lines, "\n");
}

// --- Reading input ----------------------------------------------------------

static std::string unescape(const std::string& pattern) {
    std::string out;
    for (size_t i = 0; i < pattern.size(); ++i) {
        if (pattern[i] == '\\' && i + 1 < pattern.size())
            out += pattern[++i] == 't' ? '\t' : pattern[i];
        else out += pattern[i];
    }
    return out;
}

static std::vector<Strings> read_rsv(const std::string& input, const Options& options) {
    std::vector<Strings> rows;
    for (const auto& raw : split(input, "\n")) {
        const std::string text = rstrip(raw);
        if (text.empty()) continue;
        if (options.has_separator) {
            rows.push_back(split(text, unescape(options.separator)));
            continue;
        }
        Strings cells(1);
        for (size_t i = 0; i < text.size(); ++i) {
            if (!is_space(text[i])) cells.back() += text[i];
            else if (i == 0 || !is_space(text[i - 1])) cells.emplace_back();
        }
        rows.push_back(cells);
    }
    return rows;
}

// The csv module's "excel" dialect. A blank line is a row with no cells.
static std::vector<Strings> read_csv(const std::string& input) {
    enum { ROW_START, FIELD_START, FIELD, QUOTED, QUOTE_IN_QUOTED } state = ROW_START;
    std::vector<Strings> rows;
    Strings cells;
    std::string field;
    const auto end_field = [&] {
        cells.push_back(field);
        field.clear();
    };
    const auto end_row = [&] {
        rows.push_back(cells);
        cells.clear();
        state = ROW_START;
    };
    for (char c : input) {
        if (state == QUOTED) {
            if (c == '"') state = QUOTE_IN_QUOTED;
            else field += c;
        } else if (c == '\n') {
            if (state != ROW_START) end_field();
            end_row();
        } else if (c == ',') {
            end_field();
            state = FIELD_START;
        } else if (c == '"' && (state == ROW_START || state == FIELD_START)) {
            state = QUOTED;
        } else {
            if (c == '"' && state == QUOTE_IN_QUOTED) state = QUOTED;
            else state = FIELD;
            field += c;
        }
    }
    if (state != ROW_START) {
        end_field();
        end_row();
    }
    return rows;
}

int main(int argc, char** argv) {
    std::ios::sync_with_stdio(false);
    Options options;
    const std::map<std::string, std::string> long_names = {
        {"--headers", "-H"}, {"--read", "-r"}, {"--sep", "-s"},
        {"--float", "-F"},   {"--int", "-I"},  {"--format", "-f"}, {"--colalign", "-C"}};
    for (int i = 1; i < argc; ++i) {
        std::string name = argv[i], value;
        if (name == "-1" || name == "--header") {
            options.has_headers = true;
            options.headers = "firstrow";
            continue;
        }
        const size_t equals = name.find('=');
        if (name.rfind("--", 0) == 0) {
            const std::string full = name.substr(0, equals);
            if (equals != std::string::npos) value = name.substr(equals + 1);
            else if (i + 1 < argc) value = argv[++i];
            const auto found = long_names.find(full);
            name = found == long_names.end() ? full : found->second;
        } else if (name.size() > 2) {
            value = name.substr(2);
            name = name.substr(0, 2);
        } else if (i + 1 < argc) {
            value = argv[++i];
        }
        if (name == "-H") options.has_headers = true, options.headers = value;
        else if (name == "-r") options.reader = lower(value);
        else if (name == "-s") options.has_separator = true, options.separator = value;
        else if (name == "-F") options.floatfmt = value;
        else if (name == "-f") options.format = value;
        else if (name == "-C") {
            for (const auto& a : split(value, " "))
                if (!a.empty()) options.colalign.push_back(a);
        } else if (name != "-I") {  // -I never changes text input.
            std::cerr << "unknown option " << name << "\n";
            return 2;
        }
    }
    const std::string input((std::istreambuf_iterator<char>(std::cin)),
                            std::istreambuf_iterator<char>());
    const auto rows = options.reader == "csv" ? read_csv(input) : read_rsv(input, options);
    std::cout << tabulate(rows, options) << "\n";
}
