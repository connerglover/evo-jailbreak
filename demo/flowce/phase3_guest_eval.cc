// Emulator-only evaluator with a RAM result buffer for exact output capture.
#include "giacPCH.h"
#include <string.h>
#ifdef EVO_FLOWCE_ANSWER
#include "answer.h"
#endif

giac::context *contextptr = nullptr;
#ifdef EVO_FLOWCE_ANSWER
extern "C" volatile unsigned char focus_phase;
volatile unsigned char focus_phase;
extern "C" bool console_python_mode() { return false; }
#endif
#ifndef EVO_GIAC_UI
extern "C" volatile unsigned phase3_pass_mask;
extern "C" volatile unsigned phase3_case_count;
extern "C" char phase3_results[9][160];
volatile unsigned phase3_pass_mask = 0;
volatile unsigned phase3_case_count = 0;
char phase3_results[9][160];
#endif

extern "C" void evo_giac_init() {
    // FlowCE main1() seeds this vtable word before Giac's fast vector path.
    std::vector<giac::gen> ustlv;
    giac::ustl_vecteur_prolog = *(const unsigned *)&ustlv;
    contextptr = new giac::context;
    giac::epsilon(contextptr) = 1e-5;
    giac::angle_radian(1, contextptr);
}

extern "C" int evo_giac_eval(const char *input, char *buffer, unsigned capacity) {
    if (!contextptr || !input || !buffer || !capacity) return -1;
#ifdef EVO_FLOWCE_ANSWER
    char prepared[256];
    unsigned n = 0;
    while (n + 1 < sizeof prepared && input[n]) {
        prepared[n] = input[n];
        ++n;
    }
    if (input[n]) return -2;
    prepared[n] = 0;
    answer_prepass(prepared, sizeof prepared, true);
    giac::gen value(prepared, contextptr);
    answer_ctx answer{};
    answer_before(value, answer, prepared, true);
    if (!answer.tabled)
        value = giac::eval(value, giac::eval_level(contextptr), contextptr);
    std::string message;
    giac::gen raw;
    answer_after(value, answer, message, raw);
    std::string output = message.empty() ? answer_print(value, raw, answer) : message;
#else
    giac::gen value(input, contextptr);
    value = giac::eval(value, giac::eval_level(contextptr), contextptr);
    std::string output = value.print(contextptr);
#endif
    const char *text = output.c_str();
    unsigned i = 0;
    while (i + 1 < capacity && text[i]) {
        buffer[i] = text[i];
        ++i;
    }
    buffer[i] = 0;
    return text[i] ? -2 : (int)i;
}

#ifndef EVO_GIAC_UI
static void check(unsigned index, unsigned bit, const char *expression,
                  const char *expected) {
    evo_giac_eval(expression, phase3_results[index], sizeof phase3_results[index]);
    phase3_case_count = index + 1;
    if (strcmp(phase3_results[index], expected) == 0) phase3_pass_mask |= bit;
}

extern "C" int main() {
    evo_giac_init();
    check(0, 1, "1+1", "2");
    check(1, 2, "factor(x^2-1)", "(x-1)*(x+1)");
    check(2, 4, "diff(x^3,x)", "3*x^2");
    check(3, 8, "integrate(x,x)", "x^2/2");
    check(4, 16, "integrate(1/(x+1),x)", "ln(abs(x+1))");
    check(5, 32, "partfrac(1/(x^2-1))", "1/2/(x-1)-1/2/(x+1)");
    check(6, 64, "solve(x^2=2,x)", "list[-sqrt(2), sqrt(2)]");
    check(7, 128, "normal((x^2-1)/(x-1))", "x+1");
    check(8, 256, "sin(pi/2)", "1");
    return phase3_pass_mask == 511 ? 0 : 1;
}
#endif
