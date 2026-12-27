// Only a small part of this cross changes, even though at least one sample
// has a measurable contrast or luma change. Count the center only once.
static float changed, strongest;
static bool isolated;

void observe(float4 s) {
    float signal=max(abs(s.x-s.y),0.5*abs(s.z-s.w));
    changed+=signal>5.0/255.0 ? 1.0 : 0.0;
    strongest=max(strongest,signal);
}
