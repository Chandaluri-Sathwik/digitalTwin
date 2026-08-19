using System.Collections;
using System.Collections.Generic;
using UnityEngine;

public enum FillAxis
{
    X,
    Y,
    Z
}

public class LiquidMotionController : MonoBehaviour
{
    [Header("API")]
    public DigitalTwinApiClient apiClient;
    public DigitalTwinUIController uiController;

    public int dataset = 1;
    public int cycleCounter = 25136;

    [Header("Cycle Loop")]
    public int cycleStep = 1;
    public int maxMissingCyclesBeforeRestart = 5;

    [Header("Granules And Liquid")]
    public Transform hopperGranules;
    public Transform barrelLiquid;
    public Transform sprueLiquid;
    public Transform moldLiquid;

    [Header("Pellet Physics")]
    public bool syncPelletPhysicsToCycle = true;
    public float pelletPhysicsStartProgress = 0.10f;
    public float pelletPhysicsEndProgress = 0.45f;

    [Header("Mold Ejection")]
    public Transform movingMold;
    public FillAxis moldOpenAxis = FillAxis.X;
    public float moldOpenDistance = 1.2f;
    public FillAxis partReleaseAxis = FillAxis.Y;
    public float partReleaseDistance = 0.35f;
    public FillAxis partEjectAxis = FillAxis.X;
    public float partEjectDistance = 0.8f;
    public float ejectionStartProgress = 0.90f;
    public float moldOpenEndProgress = 0.93f;
    public float partReleaseEndProgress = 0.96f;
    public float partEjectEndProgress = 0.985f;

    [Header("Screw")]
    public Transform screw;
    public FillAxis screwMoveAxis = FillAxis.X;
    public float screwPushDistance = 1.5f;
    public float barrelFillEndProgress = 0.45f;
    public float screwPushEndProgress = 0.95f;

    [Header("Liquid Renderers")]
    public Renderer barrelRenderer;
    public Renderer sprueRenderer;
    public Renderer moldRenderer;

    [Header("Fill Axis")]
    public FillAxis barrelFillAxis = FillAxis.X;
    public FillAxis sprueFillAxis = FillAxis.Y;
    public FillAxis moldFillAxis = FillAxis.X;

    [Header("Fill Amount")]
    public float maxBarrelFill = 2.5f;
    public float maxSprueFill = 1.2f;
    public float maxMoldFill = 1.5f;
    public float emptyFill = 0.01f;
    public float barrelFillAfterInjection = 0.25f;

    [Header("Fill Direction")]
    public float barrelFillDirection = 1f;
    public float sprueFillDirection = 1f;
    public float moldFillDirection = 1f;

    [Header("Fill Anchor")]
    public float barrelFillHalfLength = 0.5f;
    public float sprueFillHalfLength = 1f;
    public float moldFillHalfLength = 0.5f;

    [Header("Animation")]
    public float playbackSpeed = 1.0f;
    public int animationFrameCount = 180;
    public bool loopAnimation = true;
    public bool stopAnimationOnSafetyStop = true;

    [Header("Pressure Colors")]
    public Color lowPressureColor = new Color(1f, 0.45f, 0.05f);
    public Color highPressureColor = new Color(1f, 0.02f, 0f);
    public Color coolingSprueColor = new Color(0.15f, 0.55f, 1f);
    public Color coolingMoldColor = new Color(0.1f, 0.75f, 1f);

    private const float ReadyEnd = 0.10f;
    private const float DosingEnd = 0.25f;
    private const float InjectionEnd = 0.45f;
    private const float CavityFillEnd = 0.60f;
    private const float PackingEnd = 0.75f;
    private const float CoolingEnd = 0.90f;
    private const float MoldOpenEnd = 0.93f;
    private const float PartReleaseEnd = 0.96f;
    private const float PartEjectEnd = 0.985f;

    private CycleTimeseriesResponse currentCycle;
    private CycleSimulationResponse currentSimulation;
    private Renderer[] pelletRenderers;
    private Rigidbody[] pelletRigidbodies;
    private Vector3[] pelletStartLocalPositions;
    private Quaternion[] pelletStartLocalRotations;

    private Vector3 screwStartPosition;
    private Vector3 screwPushedPosition;
    private Vector3 barrelLiquidStartPosition;
    private Vector3 sprueLiquidStartPosition;
    private Vector3 moldLiquidStartPosition;
    private Vector3 movingMoldStartPosition;
    private Vector3 movingMoldOpenPosition;
    private Vector3 sprueLiquidEjectionBasePosition;
    private Vector3 moldLiquidEjectionBasePosition;
    private Vector3 barrelLiquidFixedEdge;
    private Vector3 sprueLiquidFixedEdge;
    private Vector3 moldLiquidFixedEdge;
    private bool safetyStopRequested;
    private bool ejectionBaseCaptured;
    private bool pelletPhysicsActive;

    void Start()
    {
        if (hopperGranules != null)
        {
            pelletRenderers = hopperGranules.GetComponentsInChildren<Renderer>();
            pelletRigidbodies = hopperGranules.GetComponentsInChildren<Rigidbody>();
            CapturePelletStartTransforms();
            SetPelletPhysicsActive(false);
        }

        if (screw != null)
        {
            screwStartPosition = screw.localPosition;
            screwPushedPosition = screwStartPosition + AxisVector(screwMoveAxis) * Mathf.Abs(screwPushDistance);
        }

        if (barrelLiquid != null)
        {
            barrelLiquidStartPosition = barrelLiquid.localPosition;
            barrelLiquidFixedEdge = GetFixedFillEdge(barrelLiquid, barrelFillAxis, barrelLiquidStartPosition, emptyFill, barrelFillDirection);
        }

        if (sprueLiquid != null)
        {
            sprueLiquidStartPosition = sprueLiquid.localPosition;
            sprueLiquidFixedEdge = GetFixedFillEdge(sprueLiquid, sprueFillAxis, sprueLiquidStartPosition, emptyFill, sprueFillDirection);
        }

        if (moldLiquid != null)
        {
            moldLiquidStartPosition = moldLiquid.localPosition;
            moldLiquidFixedEdge = GetFixedFillEdge(moldLiquid, moldFillAxis, moldLiquidStartPosition, emptyFill, moldFillDirection);
        }

        if (movingMold != null)
        {
            movingMoldStartPosition = movingMold.localPosition;
            movingMoldOpenPosition = movingMoldStartPosition + AxisVector(moldOpenAxis) * moldOpenDistance;
        }

        ResetVisuals();
        StartCoroutine(BootAndPlay());
    }

    IEnumerator BootAndPlay()
    {
        bool backendOk = false;

        uiController?.SetBackendStatus("checking...");

        yield return apiClient.GetHealth(ok =>
        {
            backendOk = ok;
        });

        if (!backendOk)
        {
            uiController?.SetBackendStatus("offline");
            Debug.LogError("Backend is not running.");
            yield break;
        }

        uiController?.SetBackendStatus("online");

        yield return apiClient.GetSchema(schema =>
        {
            uiController?.SetSchema(schema);
        });

        int firstCycleCounter = cycleCounter;
        int activeCycleCounter = cycleCounter;
        int missingCycles = 0;

        while (true)
        {
            bool cyclePlayed = false;

            yield return LoadAndPlayCycle(activeCycleCounter, played =>
            {
                cyclePlayed = played;
            });

            if (safetyStopRequested)
                yield break;

            if (!loopAnimation)
                yield break;

            activeCycleCounter += Mathf.Max(1, cycleStep);

            if (cyclePlayed)
            {
                missingCycles = 0;
            }
            else
            {
                missingCycles++;

                if (missingCycles >= maxMissingCyclesBeforeRestart)
                {
                    activeCycleCounter = firstCycleCounter;
                    missingCycles = 0;
                }
            }
        }
    }

    IEnumerator LoadAndPlayCycle(int activeCycleCounter, System.Action<bool> onDone)
    {
        currentCycle = null;
        currentSimulation = null;
        safetyStopRequested = false;

        uiController?.SetCycleLoading(activeCycleCounter);

        yield return apiClient.GetCycleTimeseries(dataset, activeCycleCounter, response =>
        {
            currentCycle = response;
        });

        if (currentCycle == null)
        {
            Debug.LogWarning($"Cycle {activeCycleCounter} was not available.");
            onDone?.Invoke(false);
            yield break;
        }

        yield return apiClient.GetCycleSimulation(dataset, activeCycleCounter, animationFrameCount, response =>
        {
            currentSimulation = response;
        });

        Dictionary<string, object> cycleValues = GetCurrentCycleValues(activeCycleCounter);
        uiController?.SetParameters(cycleValues);

        bool predictionDone = false;
        bool recommendationDone = false;

        StartCoroutine(RunPrediction(cycleValues, () =>
        {
            predictionDone = true;
        }));

        StartCoroutine(RunRecommendation(cycleValues, () =>
        {
            recommendationDone = true;
        }));

        if (stopAnimationOnSafetyStop && IsFinalPredictionSafetyStop())
        {
            yield return WaitForPredictionAndRecommendation(
                () => predictionDone,
                () => recommendationDone
            );

            safetyStopRequested = true;
            uiController?.SetBackendStatus($"STOP cycle {activeCycleCounter}");
            onDone?.Invoke(true);
            yield break;
        }

        uiController?.SetBackendStatus($"simulating cycle {activeCycleCounter}");

        yield return PlayLiquidAnimation();

        yield return WaitForPredictionAndRecommendation(
            () => predictionDone,
            () => recommendationDone
        );

        onDone?.Invoke(true);
    }

    IEnumerator PlayLiquidAnimation()
    {
        SignalPoint[] flow = currentCycle.signals.injection_flow;
        SignalPoint[] pressure = currentCycle.signals.injection_pressure;

        if (flow == null || flow.Length == 0)
        {
            Debug.LogError("No injection_flow data found.");
            yield break;
        }

        float maxPressure = pressure != null && pressure.Length > 0 ? GetMax(pressure) : 1f;

        ResetVisuals();

        int frameCount = Mathf.Max(animationFrameCount, flow.Length, 2);

        for (int i = 0; i < frameCount; i++)
        {
            float progress = (float)i / (frameCount - 1);

            AnimatePath(progress);
            AnimateScrew(progress);
            AnimateEjection(progress);
            UpdateLiveCyclePanel(progress);

            if (stopAnimationOnSafetyStop && IsSafetyStop(progress))
            {
                safetyStopRequested = true;
                uiController?.SetBackendStatus($"STOP cycle {currentCycle.cycle_counter}");
                yield break;
            }

            if (pressure != null && pressure.Length > 0)
            {
                int pressureIndex = Mathf.Clamp(Mathf.RoundToInt(progress * (pressure.Length - 1)), 0, pressure.Length - 1);
                float pressure01 = Mathf.Clamp01(Mathf.Abs(pressure[pressureIndex].value) / maxPressure);
                ApplyPressureColor(progress, GetVisualPressure(progress, pressure01));
            }

            float delay = 0.02f / Mathf.Max(playbackSpeed, 0.01f);
            yield return new WaitForSeconds(delay);
        }
    }

    void ResetVisuals()
    {
        ResetPellets();

        if (pelletRenderers != null)
        {
            foreach (Renderer pellet in pelletRenderers)
                pellet.enabled = true;
        }

        SetAnchoredFill(barrelLiquid, barrelFillAxis, emptyFill, barrelLiquidFixedEdge, barrelFillDirection);
        SetAnchoredFill(sprueLiquid, sprueFillAxis, emptyFill, sprueLiquidFixedEdge, sprueFillDirection);
        SetAnchoredFill(moldLiquid, moldFillAxis, 0f, moldLiquidFixedEdge, moldFillDirection);
        ejectionBaseCaptured = false;

        if (screw != null)
            screw.localPosition = screwPushedPosition;

        if (movingMold != null)
            movingMold.localPosition = movingMoldStartPosition;
    }

    void AnimatePath(float progress)
    {
        if (progress < ReadyEnd)
        {
            AnimateGranules(0f);

            SetAnchoredFill(barrelLiquid, barrelFillAxis, 0f, barrelLiquidFixedEdge, barrelFillDirection);
            SetAnchoredFill(sprueLiquid, sprueFillAxis, 0f, sprueLiquidFixedEdge, sprueFillDirection);
            SetAnchoredFill(moldLiquid, moldFillAxis, 0f, moldLiquidFixedEdge, moldFillDirection);
        }
        else if (progress < DosingEnd)
        {
            float localProgress = SmoothMotion(Mathf.InverseLerp(ReadyEnd, DosingEnd, progress));

            AnimateGranules(localProgress);

            SetAnchoredFill(barrelLiquid, barrelFillAxis, Mathf.Lerp(emptyFill, maxBarrelFill, localProgress), barrelLiquidFixedEdge, barrelFillDirection);
            SetAnchoredFill(sprueLiquid, sprueFillAxis, 0f, sprueLiquidFixedEdge, sprueFillDirection);
            SetAnchoredFill(moldLiquid, moldFillAxis, 0f, moldLiquidFixedEdge, moldFillDirection);
        }
        else if (progress < InjectionEnd)
        {
            float localProgress = SmoothMotion(Mathf.InverseLerp(DosingEnd, InjectionEnd, progress));

            AnimateGranules(1f);

            SetAnchoredFill(barrelLiquid, barrelFillAxis, maxBarrelFill, barrelLiquidFixedEdge, barrelFillDirection);
            SetAnchoredFill(sprueLiquid, sprueFillAxis, Mathf.Lerp(emptyFill, maxSprueFill, localProgress), sprueLiquidFixedEdge, sprueFillDirection);
            SetAnchoredFill(moldLiquid, moldFillAxis, 0f, moldLiquidFixedEdge, moldFillDirection);
        }
        else if (progress < CavityFillEnd)
        {
            float localProgress = SmoothMotion(Mathf.InverseLerp(InjectionEnd, CavityFillEnd, progress));

            AnimateGranules(1f);

            SetAnchoredFill(barrelLiquid, barrelFillAxis, maxBarrelFill, barrelLiquidFixedEdge, barrelFillDirection);
            SetAnchoredFill(sprueLiquid, sprueFillAxis, maxSprueFill, sprueLiquidFixedEdge, sprueFillDirection);
            SetAnchoredFill(moldLiquid, moldFillAxis, Mathf.Lerp(emptyFill, maxMoldFill, localProgress), moldLiquidFixedEdge, moldFillDirection);
        }
        else
        {
            AnimateGranules(1f);

            SetAnchoredFill(barrelLiquid, barrelFillAxis, maxBarrelFill, barrelLiquidFixedEdge, barrelFillDirection);
            SetAnchoredFill(sprueLiquid, sprueFillAxis, maxSprueFill, sprueLiquidFixedEdge, sprueFillDirection);
            SetAnchoredFill(moldLiquid, moldFillAxis, maxMoldFill, moldLiquidFixedEdge, moldFillDirection);
        }
    }

    void AnimateScrew(float progress)
    {
        if (screw == null)
            return;

        if (progress < ReadyEnd)
        {
            screw.localPosition = screwPushedPosition;
        }
        else if (progress < DosingEnd)
        {
            float retractProgress = Mathf.InverseLerp(ReadyEnd, DosingEnd, progress);
            screw.localPosition = Vector3.Lerp(screwPushedPosition, screwStartPosition, SmoothMotion(retractProgress));
        }
        else if (progress < InjectionEnd)
        {
            float pushProgress = Mathf.InverseLerp(DosingEnd, InjectionEnd, progress);
            screw.localPosition = Vector3.Lerp(screwStartPosition, screwPushedPosition, SmoothMotion(pushProgress));
        }
        else
        {
            screw.localPosition = screwPushedPosition;
        }
    }

    void AnimateGranules(float progress)
    {
        UpdatePelletPhysics(progress);

        if (pelletRenderers == null || pelletRenderers.Length == 0)
            return;

        int visibleCount = Mathf.RoundToInt(Mathf.Lerp(pelletRenderers.Length, pelletRenderers.Length * 0.35f, progress));

        for (int i = 0; i < pelletRenderers.Length; i++)
            pelletRenderers[i].enabled = i < visibleCount;
    }

    void CapturePelletStartTransforms()
    {
        if (hopperGranules == null)
            return;

        int childCount = hopperGranules.childCount;
        pelletStartLocalPositions = new Vector3[childCount];
        pelletStartLocalRotations = new Quaternion[childCount];

        for (int i = 0; i < childCount; i++)
        {
            Transform pellet = hopperGranules.GetChild(i);
            pelletStartLocalPositions[i] = pellet.localPosition;
            pelletStartLocalRotations[i] = pellet.localRotation;
        }
    }

    void ResetPellets()
    {
        if (hopperGranules == null || pelletStartLocalPositions == null || pelletStartLocalRotations == null)
            return;

        SetPelletPhysicsActive(false);

        int childCount = Mathf.Min(hopperGranules.childCount, pelletStartLocalPositions.Length);

        for (int i = 0; i < childCount; i++)
        {
            Transform pellet = hopperGranules.GetChild(i);
            pellet.localPosition = pelletStartLocalPositions[i];
            pellet.localRotation = pelletStartLocalRotations[i];
        }
    }

    void UpdatePelletPhysics(float progress)
    {
        if (!syncPelletPhysicsToCycle)
            return;

        bool shouldSimulate = progress >= pelletPhysicsStartProgress && progress < pelletPhysicsEndProgress;
        SetPelletPhysicsActive(shouldSimulate);
    }

    void SetPelletPhysicsActive(bool active)
    {
        if (pelletRigidbodies == null || pelletRigidbodies.Length == 0)
            return;

        pelletPhysicsActive = active;

        foreach (Rigidbody pelletBody in pelletRigidbodies)
        {
            if (pelletBody == null)
                continue;

            if (!active)
            {
                pelletBody.velocity = Vector3.zero;
                pelletBody.angularVelocity = Vector3.zero;
            }

            pelletBody.useGravity = active;
            pelletBody.isKinematic = !active;
        }
    }

    void AnimateEjection(float progress)
    {
        if (movingMold != null)
        {
            if (progress < CoolingEnd)
            {
                movingMold.localPosition = movingMoldStartPosition;
            }
            else if (progress < MoldOpenEnd)
            {
                float openProgress = SmoothMotion(Mathf.InverseLerp(CoolingEnd, MoldOpenEnd, progress));
                movingMold.localPosition = Vector3.Lerp(movingMoldStartPosition, movingMoldOpenPosition, openProgress);
            }
            else if (progress < PartEjectEnd)
            {
                movingMold.localPosition = movingMoldOpenPosition;
            }
            else
            {
                float closeProgress = SmoothMotion(Mathf.InverseLerp(PartEjectEnd, 1f, progress));
                movingMold.localPosition = Vector3.Lerp(movingMoldOpenPosition, movingMoldStartPosition, closeProgress);
            }
        }

        if (progress < MoldOpenEnd)
            return;

        if (!ejectionBaseCaptured)
        {
            CaptureEjectionBasePositions();
            ejectionBaseCaptured = true;
        }

        Vector3 releaseOffset = AxisVector(partReleaseAxis) * partReleaseDistance;
        Vector3 ejectOffset = AxisVector(partEjectAxis) * partEjectDistance;

        if (progress < PartReleaseEnd)
        {
            float releaseProgress = SmoothMotion(Mathf.InverseLerp(MoldOpenEnd, PartReleaseEnd, progress));
            SetEjectedPartOffset(releaseOffset * releaseProgress);
        }
        else if (progress < PartEjectEnd)
        {
            float ejectProgress = SmoothMotion(Mathf.InverseLerp(PartReleaseEnd, PartEjectEnd, progress));
            SetEjectedPartOffset(releaseOffset + ejectOffset * ejectProgress);
        }
        else
        {
            SetEjectedPartOffset(releaseOffset + ejectOffset);
            SetRenderersVisible(sprueLiquid, false);
            SetRenderersVisible(moldLiquid, false);
        }
    }

    float GetEffectiveEjectionStart(float pushEnd)
    {
        return Mathf.Clamp(Mathf.Max(ejectionStartProgress, pushEnd + 0.005f), pushEnd + 0.005f, 0.965f);
    }

    float GetTimelineEnd(float requestedProgress, float previousProgress, float preferredDuration, float latestProgress)
    {
        float minimumProgress = previousProgress + 0.001f;

        if (minimumProgress >= latestProgress)
            return latestProgress;

        float targetProgress = Mathf.Max(requestedProgress, previousProgress + preferredDuration);
        return Mathf.Clamp(targetProgress, minimumProgress, latestProgress);
    }

    void SetEjectedPartOffset(Vector3 offset)
    {
        if (sprueLiquid != null)
            sprueLiquid.localPosition = sprueLiquidEjectionBasePosition + offset;

        if (moldLiquid != null)
            moldLiquid.localPosition = moldLiquidEjectionBasePosition + offset;
    }

    void CaptureEjectionBasePositions()
    {
        if (sprueLiquid != null)
            sprueLiquidEjectionBasePosition = sprueLiquid.localPosition;

        if (moldLiquid != null)
            moldLiquidEjectionBasePosition = moldLiquid.localPosition;
    }

    void SetRenderersVisible(Transform target, bool visible)
    {
        if (target == null)
            return;

        Renderer[] renderers = target.GetComponentsInChildren<Renderer>();

        foreach (Renderer targetRenderer in renderers)
            targetRenderer.enabled = visible;
    }

    float SmoothMotion(float progress)
    {
        progress = Mathf.Clamp01(progress);
        return progress * progress * (3f - 2f * progress);
    }

    void ApplyPressureColor(float progress, float pressure01)
    {
        Color color = Color.Lerp(lowPressureColor, highPressureColor, pressure01);
        float coolingProgress = GetCoolingColorProgress(progress);

        ApplyMaterialColor(barrelRenderer, color, pressure01);
        ApplyMaterialColor(sprueRenderer, Color.Lerp(color, coolingSprueColor, coolingProgress), pressure01);
        ApplyMaterialColor(moldRenderer, Color.Lerp(color, coolingMoldColor, coolingProgress), pressure01);
    }

    void ApplyMaterialColor(Renderer targetRenderer, Color color, float intensity)
    {
        if (targetRenderer == null)
            return;

        targetRenderer.material.color = color;

        if (targetRenderer.material.HasProperty("_EmissionColor"))
        {
            targetRenderer.material.EnableKeyword("_EMISSION");
            targetRenderer.material.SetColor("_EmissionColor", color * Mathf.Lerp(0.4f, 2.5f, intensity));
        }
    }

    void SetFillScale(Transform target, FillAxis axis, float amount)
    {
        if (target == null)
            return;

        Vector3 scale = target.localScale;

        if (axis == FillAxis.X)
            scale.x = amount;
        else if (axis == FillAxis.Y)
            scale.y = amount;
        else
            scale.z = amount;

        target.localScale = scale;
    }

    Vector3 GetFixedFillEdge(Transform target, FillAxis axis, Vector3 centerPosition, float amount, float direction)
    {
        float fillDirection = direction >= 0f ? 1f : -1f;
        Vector3 fillAxis = target.localRotation * AxisVector(axis);

        return centerPosition - fillAxis * (amount * GetFillHalfLength(target) * fillDirection);
    }

    void SetAnchoredFill(Transform target, FillAxis axis, float amount, Vector3 fixedEdge, float direction)
    {
        if (target == null)
            return;

        float fillDirection = direction >= 0f ? 1f : -1f;
        Vector3 fillAxis = target.localRotation * AxisVector(axis);

        SetFillScale(target, axis, amount);
        target.localPosition = fixedEdge + fillAxis * (amount * GetFillHalfLength(target) * fillDirection);

        Renderer[] renderers = target.GetComponentsInChildren<Renderer>();
        bool visible = amount > 0.0001f;

        foreach (Renderer fillRenderer in renderers)
            fillRenderer.enabled = visible;
    }

    float GetFillHalfLength(Transform target)
    {
        if (target == sprueLiquid)
            return Mathf.Max(0.0001f, sprueFillHalfLength);

        if (target == barrelLiquid)
            return Mathf.Max(0.0001f, barrelFillHalfLength);

        if (target == moldLiquid)
            return Mathf.Max(0.0001f, moldFillHalfLength);

        return 0.5f;
    }

    Vector3 AxisVector(FillAxis axis)
    {
        if (axis == FillAxis.X)
            return Vector3.right;

        if (axis == FillAxis.Y)
            return Vector3.up;

        return Vector3.forward;
    }

    float GetMax(SignalPoint[] points)
    {
        float max = 0.0001f;

        foreach (SignalPoint point in points)
            max = Mathf.Max(max, Mathf.Abs(point.value));

        return max;
    }

    Dictionary<string, object> GetCurrentCycleValues(int activeCycleCounter)
    {
        if (currentSimulation != null && currentSimulation.values != null)
            return currentSimulation.values;

        return new Dictionary<string, object>
        {
            { "dataset", dataset },
            { "cycle_counter", activeCycleCounter }
        };
    }

    IEnumerator RunPrediction(Dictionary<string, object> values, System.Action onDone)
    {
        PredictResponse prediction = null;

        yield return apiClient.Predict(values, response =>
        {
            prediction = response;
        });

        if (prediction == null)
        {
            Debug.LogError("Prediction failed.");
            onDone?.Invoke();
            yield break;
        }

        uiController?.SetPrediction(prediction);
        uiController?.SetDefects(prediction);
        uiController?.SetConfidence(prediction.prediction_uncertainty);

        Debug.Log("Prediction complete.");
        onDone?.Invoke();
    }

    IEnumerator RunRecommendation(Dictionary<string, object> values, System.Action onDone)
    {
        RecommendationResponse recommendation = null;

        yield return apiClient.Recommend(values, response =>
        {
            recommendation = response;
        });

        if (recommendation == null)
        {
            Debug.LogError("Recommendation failed.");
            onDone?.Invoke();
            yield break;
        }

        uiController?.SetRecommendation(recommendation);

        Debug.Log("Recommendation complete.");
        onDone?.Invoke();
    }

    IEnumerator WaitForPredictionAndRecommendation(System.Func<bool> predictionDone, System.Func<bool> recommendationDone)
    {
        while (!predictionDone() || !recommendationDone())
        {
            uiController?.SetBackendStatus("waiting for predict and recommend...");
            yield return null;
        }
    }

    float GetVisualPressure(float progress, float pressure01)
    {
        if (progress < PackingEnd)
            return pressure01;

        if (progress < CoolingEnd)
        {
            float coolingProgress = SmoothMotion(Mathf.InverseLerp(PackingEnd, CoolingEnd, progress));
            return pressure01 * Mathf.Lerp(1f, 0.35f, coolingProgress);
        }

        return pressure01 * 0.35f;
    }

    float GetCoolingColorProgress(float progress)
    {
        if (progress < PackingEnd)
            return 0f;

        if (progress < CoolingEnd)
            return SmoothMotion(Mathf.InverseLerp(PackingEnd, CoolingEnd, progress));

        return 1f;
    }

    void UpdateLiveCyclePanel(float progress)
    {
        if (uiController == null || currentSimulation == null || currentSimulation.frames == null || currentSimulation.frames.Count == 0)
            return;

        int frameIndex = Mathf.Clamp(Mathf.RoundToInt(progress * (currentSimulation.frames.Count - 1)), 0, currentSimulation.frames.Count - 1);
        uiController.SetLiveCycle(currentSimulation.frames[frameIndex]);
    }

    bool IsSafetyStop(float progress)
    {
        if (currentSimulation == null || currentSimulation.frames == null || currentSimulation.frames.Count == 0)
            return false;

        int frameIndex = Mathf.Clamp(Mathf.RoundToInt(progress * (currentSimulation.frames.Count - 1)), 0, currentSimulation.frames.Count - 1);
        SafetyDecision decision = currentSimulation.frames[frameIndex].safety_decision;

        return decision != null && decision.action == "STOP";
    }

    bool IsFinalPredictionSafetyStop()
    {
        if (currentSimulation == null || currentSimulation.prediction == null)
            return false;

        SafetyDecision decision = currentSimulation.prediction.safety_decision;
        return decision != null && decision.action == "STOP";
    }
}
