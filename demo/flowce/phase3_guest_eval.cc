// Emulator-only evaluator with a RAM result buffer for exact output capture.
#include "giacPCH.h"
#include <string.h>

giac::context *contextptr = nullptr;
extern "C" volatile unsigned phase3_pass_mask;
extern "C" volatile unsigned phase3_case_count;
extern "C" char phase3_results[4][160];
volatile unsigned phase3_pass_mask = 0;
volatile unsigned phase3_case_count = 0;
char phase3_results[4][160];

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
    contextptr = new giac::context;
    giac::epsilon(contextptr) = 1e-5;
    giac::angle_radian(1, contextptr);
    check(0, 1, "1+1", "2");
    check(1, 2, "factor(x^2-1)", "(x-1)*(x+1)");
    check(2, 4, "diff(x^3,x)", "3*x^2");
    check(3, 8, "integrate(x,x)", "x^2/2");
    return phase3_pass_mask == 15 ? 0 : 1;
}
