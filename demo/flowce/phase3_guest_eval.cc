// Emulator-only evaluator with a RAM result buffer for exact output capture.
#include "giacPCH.h"
#include <string.h>

giac::context *contextptr = nullptr;
extern "C" volatile unsigned phase3_pass_mask;
extern "C" volatile unsigned phase3_case_count;
extern "C" char phase3_results[9][160];
volatile unsigned phase3_pass_mask = 0;
volatile unsigned phase3_case_count = 0;
char phase3_results[9][160];

static void check(unsigned index, unsigned bit, const char *expression,
                  const char *expected) {
    giac::gen value(expression, contextptr);
    value = giac::eval(value, giac::eval_level(contextptr), contextptr);
    std::string output = value.print(contextptr);
    const char *text = output.c_str();
    unsigned i = 0;
    while (i < 159 && text[i]) {
        phase3_results[index][i] = text[i];
        ++i;
    }
    phase3_results[index][i] = 0;
    phase3_case_count = index + 1;
    if (strcmp(text, expected) == 0) phase3_pass_mask |= bit;
}

extern "C" int main() {
    // FlowCE main1() seeds this vtable word before Giac's fast vector path.
    std::vector<giac::gen> ustlv;
    giac::ustl_vecteur_prolog = *(const unsigned *)&ustlv;
    contextptr = new giac::context;
    giac::epsilon(contextptr) = 1e-5;
    giac::angle_radian(1, contextptr);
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
