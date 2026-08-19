using System.Collections.Generic;
using System.Text;
using TMPro;
using UnityEngine;

public class DigitalTwinUIController : MonoBehaviour
{
    [Header("Runtime Layout")]
    public bool autoLayoutText = true;
    public float panelTextWidth = 340f;

    public TMP_Text titleText;
    public TMP_Text backendStatusText;
    public TMP_Text parametersText;
    public TMP_Text predictionText;
    public TMP_Text defectsText;
    public TMP_Text recommendationText;
    public TMP_Text liveSignalsText;
    public TMP_Text confidenceText;
    public TMP_Text schemaText;

    void Start()
    {
        ConfigureTextLayout();

        SetBackendStatus("Waiting for backend...");
        SetPrediction(null);
        SetDefects(null);
        SetRecommendation("Recommendation not requested yet.");
        SetLiveCycle(null);
        SetConfidence(null);
        SetSchema(null);
    }

    public void SetBackendStatus(string message)
    {
        if (backendStatusText != null)
            backendStatusText.text = "Backend\n" + message;
    }

    public void SetCycleLoading(int cycleCounter)
    {
        SetBackendStatus($"loading cycle {cycleCounter}");

        if (parametersText != null)
            parametersText.text = $"Cycle Inputs\nLoading cycle {cycleCounter}...";

        if (predictionText != null)
            predictionText.text = "Prediction\nLoading current cycle...";

        if (defectsText != null)
            defectsText.text = "Defect Risks\nLoading current cycle...";

        if (recommendationText != null)
            recommendationText.text = "Recommendation\nLoading current cycle...";

        if (liveSignalsText != null)
            liveSignalsText.text = "Live Cycle\nLoading current cycle...";

        if (confidenceText != null)
            confidenceText.text = "Confidence\nLoading current cycle...";
    }

    public void SetParameters(TwinValues values)
    {
        if (parametersText == null || values == null)
            return;

        parametersText.text =
            "Parameters\n" +
            $"Dataset: {values.dataset}\n" +
            $"Cycle: {values.cycle_counter}\n" +
            $"Inj P: {values.maximaler_spritzdruck:F0}\n" +
            $"Trans P: {values.umschaltspritzdruck:F0}\n" +
            $"Inj time: {values.einspritzzeit:F2}\n" +
            $"Mold temp: {values.werkzeugheizkreis_1:F0}";
    }

    public void SetParameters(Dictionary<string, object> values)
    {
        if (parametersText == null || values == null)
            return;

        StringBuilder text = new StringBuilder();
        text.AppendLine("Cycle Inputs");
        AppendParameter(text, values, "dataset", "Dataset", "F0");
        AppendParameter(text, values, "cycle_counter", "Cycle", "F0");
        AppendParameter(text, values, "cycle_time", "Cycle time", "F2");
        AppendParameter(text, values, "oeil_temperatur_ist", "Oil temp", "F1");
        AppendParameter(text, values, "mean_moisture", "Moisture", "F2");
        AppendParameter(text, values, "staudruck_ist", FriendlyName("staudruck_ist"), "F2");
        AppendParameter(text, values, "umschaltvolumen", FriendlyName("umschaltvolumen"), "F2");
        AppendParameter(text, values, "maximaler_spritzdruck", FriendlyName("maximaler_spritzdruck"), "F0");
        AppendParameter(text, values, "umschaltspritzdruck", FriendlyName("umschaltspritzdruck"), "F0");
        AppendParameter(text, values, "einspritzzeit", FriendlyName("einspritzzeit"), "F2");
        AppendParameter(text, values, "massepolster", FriendlyName("massepolster"), "F2");
        AppendParameter(text, values, "dosierzeit", FriendlyName("dosierzeit"), "F2");
        AppendParameter(text, values, "werkzeugheizkreis_1", FriendlyName("werkzeugheizkreis_1"), "F0");

        text.AppendLine($"Barrel Z1-Z4: {GetParameterText(values, "zylinderheizzone_1", "F0")}, {GetParameterText(values, "zylinderheizzone_2", "F0")}, {GetParameterText(values, "zylinderheizzone_3", "F0")}, {GetParameterText(values, "zylinderheizzone_4", "F0")}");
        text.AppendLine($"Barrel Z5-Z8: {GetParameterText(values, "zylinderheizzone_5", "F0")}, {GetParameterText(values, "zylinderheizzone_6", "F0")}, {GetParameterText(values, "zylinderheizzone_7", "F0")}, {GetParameterText(values, "zylinderheizzone_8", "F0")}");

        parametersText.text = text.ToString();
    }

    public void SetPrediction(PredictResponse prediction)
    {
        if (predictionText == null)
            return;

        if (prediction == null)
        {
            predictionText.text = "Prediction Waiting...";
            return;
        }

        string weight = "-";
        string distance = "-";

        if (prediction.quality_predictions != null)
        {
            if (prediction.quality_predictions.ContainsKey("weight"))
                weight = prediction.quality_predictions["weight"].ToString("F3");

            if (prediction.quality_predictions.ContainsKey("distance"))
                distance = prediction.quality_predictions["distance"].ToString("F1");
        }

        string confidence = prediction.prediction_uncertainty != null
            ? prediction.prediction_uncertainty.confidence_label
            : "-";

        predictionText.text =
            "Prediction\n" +
            $"Weight: {weight}  Distance: {distance}\n" +
            $"Risk: {prediction.anomaly_risk:P1}  Flag: {prediction.anomaly_flag}\n" +
            $"Confidence: {confidence}\n" +
            SafetyLine(prediction.safety_decision);
    }

    public void SetDefects(PredictResponse prediction)
    {
        if (defectsText == null)
            return;

        if (prediction == null || prediction.named_defect_risks == null)
        {
            defectsText.text = "Defects\nWaiting...";
            return;
        }

        string text = "Defect Risks\n";

        foreach (KeyValuePair<string, float> risk in prediction.named_defect_risks)
        {
            text += $"{DefectSentence(risk.Key, risk.Value)}\n";
        }

        if (prediction.defects != null && prediction.defects.Count > 0)
        {
            text += "\nFlags\n";

            foreach (DefectInfo defect in prediction.defects)
                text += $"{ShortLabel(defect.name)} is {defect.severity}: {defect.message}\n";
        }

        defectsText.text = text;
    }

    public void SetRecommendation(string message)
    {
        if (recommendationText != null)
            recommendationText.text = "Recommendation\n" + message;
    }

    void ConfigureTextLayout()
    {
        if (!autoLayoutText)
            return;

        ConfigureText(titleText, 22f, 220f, 50f);
        ConfigureText(backendStatusText, 12f, 162f, 35f);
        ConfigureText(parametersText, 9f, 120f, 145f);
        ConfigureText(predictionText, 10f, -30f, 58f);
        ConfigureText(defectsText, 9f, -95f, 105f);
        ConfigureText(recommendationText, 9f, -205f, 95f);
        ConfigureText(liveSignalsText, 9f, -305f, 85f);
        ConfigureText(confidenceText, 9f, -398f, 85f);
        ConfigureText(schemaText, 9f, -490f, 85f);
    }

    void ConfigureText(TMP_Text text, float fontSize, float y, float height)
    {
        if (text == null)
            return;

        text.fontSize = fontSize;
        text.enableAutoSizing = true;
        text.fontSizeMin = Mathf.Max(7f, fontSize - 3f);
        text.fontSizeMax = fontSize;
        text.alignment = TextAlignmentOptions.TopLeft;
        text.textWrappingMode = TextWrappingModes.Normal;
        text.overflowMode = TextOverflowModes.Truncate;
        text.margin = new Vector4(4f, 2f, 4f, 2f);

        RectTransform rect = text.rectTransform;
        rect.anchorMin = new Vector2(0.5f, 0.5f);
        rect.anchorMax = new Vector2(0.5f, 0.5f);
        rect.pivot = new Vector2(0.5f, 1f);
        rect.anchoredPosition = new Vector2(0f, y);
        rect.sizeDelta = new Vector2(panelTextWidth, height);
    }

    public void SetSchema(SchemaResponse schema)
    {
        if (schemaText == null)
            return;

        if (schema == null)
        {
            schemaText.text = "Backend Schema\nWaiting...";
            return;
        }

        int parameterCount = schema.controllable_parameters != null ? schema.controllable_parameters.Length : 0;
        int dynamicFeatureCount = schema.dynamic_features != null ? schema.dynamic_features.Length : 0;
        int rangeCount = schema.setpoint_ranges != null ? schema.setpoint_ranges.Count : 0;

        StringBuilder text = new StringBuilder();
        text.AppendLine("Backend Schema");
        text.AppendLine($"Parameters: {parameterCount}");
        text.AppendLine($"Dynamic features: {dynamicFeatureCount}");
        text.AppendLine($"Setpoint ranges: {rangeCount}");

        if (schema.controllable_parameters != null)
        {
            text.AppendLine();
            text.AppendLine("Controllable");

            int count = Mathf.Min(schema.controllable_parameters.Length, 8);
            for (int i = 0; i < count; i++)
                text.AppendLine(FriendlyName(schema.controllable_parameters[i]));
        }

        schemaText.text = text.ToString();
    }

    public void SetLiveCycle(CycleSimulationFrame frame)
    {
        if (liveSignalsText == null)
            return;

        if (frame == null)
        {
            liveSignalsText.text = "Live Cycle\nWaiting...";
            return;
        }

        StringBuilder text = new StringBuilder();
        text.AppendLine("Live Cycle");
        text.AppendLine($"timestamped_time = {frame.time:F2}s");
        text.AppendLine($"Progress: {frame.progress:P0}");
        text.AppendLine($"Phase: {frame.phase}");

        if (frame.instantaneous != null)
        {
            text.AppendLine();
            text.AppendLine("Timestamped Variables");
            AppendDictionaryValue(text, frame.instantaneous, "injection_flow", "timestamped_injection_flow", "F2");
            AppendDictionaryValue(text, frame.instantaneous, "injection_pressure", "timestamped_injection_pressure", "F1");
            AppendDictionaryValue(text, frame.instantaneous, "cavity_pressure", "timestamped_cavity_pressure", "F1");
        }

        if (frame.anomaly != null)
        {
            text.AppendLine();
            text.AppendLine($"Frame anomaly: {frame.anomaly.risk_score:P0}");
        }

        if (frame.safety_decision != null)
        {
            text.AppendLine();
            text.AppendLine(SafetyLine(frame.safety_decision));
            AppendSafetyReasons(text, frame.safety_decision, 2);
        }

        liveSignalsText.text = text.ToString();
    }

    public void SetConfidence(PredictionUncertainty uncertainty)
    {
        if (confidenceText == null)
            return;

        if (uncertainty == null)
        {
            confidenceText.text = "Confidence\nWaiting...";
            return;
        }

        StringBuilder text = new StringBuilder();
        text.AppendLine("Confidence");
        text.AppendLine($"Label: {uncertainty.confidence_label}");
        text.AppendLine($"Score: {uncertainty.confidence:P0}");
        text.AppendLine($"Checked setpoints: {uncertainty.checked_setpoints}");

        if (uncertainty.out_of_range != null && uncertainty.out_of_range.Count > 0)
        {
            text.AppendLine();
            text.AppendLine("Out of range");

            foreach (OutOfRangeInfo item in uncertainty.out_of_range)
                text.AppendLine($"{item.parameter}: {item.value:F2} ({item.min:F2}-{item.max:F2})");
        }
        else
        {
            text.AppendLine("Out of range: none");
        }

        confidenceText.text = text.ToString();
    }

    public void SetRecommendation(RecommendationResponse recommendation)
    {
        if (recommendationText == null)
            return;

        if (recommendation == null || recommendation.baseline == null || recommendation.best == null)
        {
            SetRecommendation("Waiting...");
            return;
        }

        StringBuilder text = new StringBuilder();
        text.AppendLine("Recommended Changes");

        AppendChange(text, recommendation.baseline, recommendation.best, "maximaler_spritzdruck", FriendlyName("maximaler_spritzdruck"));
        AppendChange(text, recommendation.baseline, recommendation.best, "umschaltspritzdruck", FriendlyName("umschaltspritzdruck"));
        AppendChange(text, recommendation.baseline, recommendation.best, "einspritzzeit", FriendlyName("einspritzzeit"));
        AppendChange(text, recommendation.baseline, recommendation.best, "massepolster", FriendlyName("massepolster"));
        AppendChange(text, recommendation.baseline, recommendation.best, "dosierzeit", FriendlyName("dosierzeit"));
        AppendChange(text, recommendation.baseline, recommendation.best, "werkzeugheizkreis_1", FriendlyName("werkzeugheizkreis_1"));

        text.AppendLine();
        text.AppendLine("Predicted Quality");
        AppendBeforeAfter(text, recommendation.baseline, recommendation.best, "weight_predicted", "Weight", "F3");
        AppendBeforeAfter(text, recommendation.baseline, recommendation.best, "distance_predicted", "Distance", "F2");
        AppendBeforeAfter(text, recommendation.baseline, recommendation.best, "anomaly_risk", "Anomaly risk", "P1");

        recommendationText.text = text.ToString();
    }

    static void AppendDictionaryValue(StringBuilder text, Dictionary<string, float> values, string key, string label, string format)
    {
        if (values.ContainsKey(key))
            text.AppendLine($"{label} = {values[key].ToString(format)}");
    }

    static void AppendParameter(StringBuilder text, Dictionary<string, object> values, string key, string label, string format)
    {
        if (TryGetFloat(values, key, out float value))
            text.AppendLine($"{label}: {value.ToString(format)}");
    }

    static string GetParameterText(Dictionary<string, object> values, string key, string format)
    {
        return TryGetFloat(values, key, out float value) ? value.ToString(format) : "-";
    }

    static void AppendChange(StringBuilder text, Dictionary<string, object> baseline, Dictionary<string, object> best, string key, string label)
    {
        if (!TryGetFloat(baseline, key, out float current) || !TryGetFloat(best, key, out float recommended))
            return;

        if (Mathf.Abs(current - recommended) < 0.0001f)
            return;

        text.AppendLine($"{label}: {current:F2} -> {recommended:F2}");
    }

    static void AppendBeforeAfter(StringBuilder text, Dictionary<string, object> baseline, Dictionary<string, object> best, string key, string label, string format)
    {
        if (!TryGetFloat(baseline, key, out float current) || !TryGetFloat(best, key, out float recommended))
            return;

        text.AppendLine($"{label}: {current.ToString(format)} -> {recommended.ToString(format)}");
    }

    static bool TryGetFloat(Dictionary<string, object> values, string key, out float value)
    {
        value = 0f;

        if (values == null || !values.ContainsKey(key) || values[key] == null)
            return false;

        if (values[key] is float floatValue)
        {
            value = floatValue;
            return true;
        }

        if (values[key] is double doubleValue)
        {
            value = (float)doubleValue;
            return true;
        }

        return float.TryParse(values[key].ToString(), out value);
    }

    static string ShortLabel(string value)
    {
        return value
            .Replace("_", " ")
            .Replace("sink mark", "sink")
            .Replace("burn mark", "burn")
            .Replace("short shot", "short")
            .Replace("out of tolerance", "OOT");
    }

    static string DefectSentence(string defectName, float risk)
    {
        string label = ShortLabel(defectName);
        return $"There is a {risk:P0} risk of {label}.";
    }

    static string SafetyLine(SafetyDecision decision)
    {
        if (decision == null || string.IsNullOrEmpty(decision.action))
            return "Machine: CHECK";

        return $"Machine: {decision.action}";
    }

    static void AppendSafetyReasons(StringBuilder text, SafetyDecision decision, int maxReasons)
    {
        if (decision == null || decision.reasons == null)
            return;

        int count = Mathf.Min(maxReasons, decision.reasons.Count);
        for (int i = 0; i < count; i++)
            text.AppendLine(decision.reasons[i]);
    }

    static string FriendlyName(string key)
    {
        switch (key)
        {
            case "dataset":
                return "Dataset";
            case "cycle_counter":
                return "Cycle";
            case "cycle_time":
                return "Cycle time";
            case "oeil_temperatur_ist":
                return "Oil temperature";
            case "mean_moisture":
                return "Moisture";
            case "staudruck_ist":
                return "Back pressure";
            case "umschaltvolumen":
                return "Switch-over volume";
            case "maximaler_spritzdruck":
                return "Maximum injection pressure";
            case "umschaltspritzdruck":
                return "Transfer pressure";
            case "einspritzzeit":
                return "Injection time";
            case "massepolster":
                return "Cushion";
            case "dosierzeit":
                return "Dosing time";
            case "werkzeugheizkreis_1":
                return "Mold temperature";
            case "zylinderheizzone_1":
                return "Barrel temperature zone 1";
            case "zylinderheizzone_2":
                return "Barrel temperature zone 2";
            case "zylinderheizzone_3":
                return "Barrel temperature zone 3";
            case "zylinderheizzone_4":
                return "Barrel temperature zone 4";
            case "zylinderheizzone_5":
                return "Barrel temperature zone 5";
            case "zylinderheizzone_6":
                return "Barrel temperature zone 6";
            case "zylinderheizzone_7":
                return "Barrel temperature zone 7";
            case "zylinderheizzone_8":
                return "Barrel temperature zone 8";
            default:
                return ShortLabel(key);
        }
    }
}
