using System;
using System.Collections.Generic;

[Serializable]
public class PredictResponse
{
    public Dictionary<string, float> quality_predictions;
    public float anomaly_score;
    public bool anomaly_flag;
    public float anomaly_risk;
    public Dictionary<string, float> named_defect_risks;
    public List<DefectInfo> defects;
    public PredictionUncertainty prediction_uncertainty;
    public SafetyDecision safety_decision;
}

[Serializable]
public class DefectInfo
{
    public string name;
    public string severity;
    public string target;
    public float predicted;
    public float goal;
    public string message;
}

[Serializable]
public class PredictionUncertainty
{
    public float confidence;
    public string confidence_label;
    public int checked_setpoints;
    public List<OutOfRangeInfo> out_of_range;
}

[Serializable]
public class OutOfRangeInfo
{
    public string parameter;
    public float value;
    public float min;
    public float max;
}

[Serializable]
public class SafetyDecision
{
    public string action;
    public string severity;
    public List<string> reasons;
}
