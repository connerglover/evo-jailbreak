/* Tiny relocatable-data probe. This is not a FlowEVO app. */
int evo_pic_value = 7;
int evo_pic_other;

int evo_pic_sum(int argument) {
    evo_pic_other += argument;
    return evo_pic_value + evo_pic_other;
}
