using System;
using System.Collections;
using System.Collections.Generic;
using Newtonsoft.Json;
using UnityEngine;
using UnityEngine.Networking;

public class DigitalTwinApiClient : MonoBehaviour
{
    public string baseUrl = "http://localhost:8000";

    public IEnumerator GetHealth(Action<bool> onDone)
    {
        using UnityWebRequest request = UnityWebRequest.Get(baseUrl + "/health");
        yield return request.SendWebRequest();

        bool ok = request.result == UnityWebRequest.Result.Success;
        onDone?.Invoke(ok);
    }

    public IEnumerator GetCycleTimeseries(int dataset, int cycleCounter, Action<CycleTimeseriesResponse> onDone)
    {
        string url = $"{baseUrl}/cycles/{dataset}/{cycleCounter}/timeseries";

        using UnityWebRequest request = UnityWebRequest.Get(url);
        yield return request.SendWebRequest();

        if (request.result != UnityWebRequest.Result.Success)
        {
            Debug.LogError("Timeseries API failed: " + request.error);
            Debug.LogError(request.downloadHandler.text);
            onDone?.Invoke(null);
            yield break;
        }

        CycleTimeseriesResponse response =
            JsonConvert.DeserializeObject<CycleTimeseriesResponse>(request.downloadHandler.text);

        onDone?.Invoke(response);
    }

    public IEnumerator GetSchema(Action<SchemaResponse> onDone)
    {
        string url = baseUrl + "/schema";

        using UnityWebRequest request = UnityWebRequest.Get(url);
        yield return request.SendWebRequest();

        if (request.result != UnityWebRequest.Result.Success)
        {
            Debug.LogError("Schema API failed: " + request.error);
            Debug.LogError(request.downloadHandler.text);
            onDone?.Invoke(null);
            yield break;
        }

        SchemaResponse response =
            JsonConvert.DeserializeObject<SchemaResponse>(request.downloadHandler.text);

        onDone?.Invoke(response);
    }

    public IEnumerator GetCycleSimulation(int dataset, int cycleCounter, int maxFrames, Action<CycleSimulationResponse> onDone)
    {
        string url = $"{baseUrl}/cycles/{dataset}/{cycleCounter}/simulation?max_frames={maxFrames}";

        using UnityWebRequest request = UnityWebRequest.Get(url);
        yield return request.SendWebRequest();

        if (request.result != UnityWebRequest.Result.Success)
        {
            Debug.LogError("Simulation API failed: " + request.error);
            Debug.LogError(request.downloadHandler.text);
            onDone?.Invoke(null);
            yield break;
        }

        CycleSimulationResponse response =
            JsonConvert.DeserializeObject<CycleSimulationResponse>(request.downloadHandler.text);

        onDone?.Invoke(response);
    }

    public IEnumerator Predict(TwinValues values, Action<PredictResponse> onDone)
    {
        yield return Predict((object)values, onDone);
    }

    public IEnumerator Predict(Dictionary<string, object> values, Action<PredictResponse> onDone)
    {
        yield return Predict((object)values, onDone);
    }

    IEnumerator Predict(object values, Action<PredictResponse> onDone)
    {
        yield return PostTwinRequest(baseUrl + "/predict", values, text =>
        {
            PredictResponse response =
                JsonConvert.DeserializeObject<PredictResponse>(text);

            onDone?.Invoke(response);
        },
        () => onDone?.Invoke(null),
        "Predict API failed: ");
    }

    public IEnumerator Recommend(TwinValues values, Action<RecommendationResponse> onDone)
    {
        yield return Recommend((object)values, onDone);
    }

    public IEnumerator Recommend(Dictionary<string, object> values, Action<RecommendationResponse> onDone)
    {
        yield return Recommend((object)values, onDone);
    }

    IEnumerator Recommend(object values, Action<RecommendationResponse> onDone)
    {
        yield return PostTwinRequest(baseUrl + "/recommend", values, text =>
        {
            RecommendationResponse response =
                JsonConvert.DeserializeObject<RecommendationResponse>(text);

            onDone?.Invoke(response);
        },
        () => onDone?.Invoke(null),
        "Recommend API failed: ");
    }

    IEnumerator PostTwinRequest(string url, object values, Action<string> onSuccess, Action onFailure, string errorPrefix)
    {
        TwinRequest body = new TwinRequest
        {
            values = values
        };

        string json = JsonConvert.SerializeObject(body);
        byte[] bodyRaw = System.Text.Encoding.UTF8.GetBytes(json);

        using UnityWebRequest request = new UnityWebRequest(url, "POST");
        request.uploadHandler = new UploadHandlerRaw(bodyRaw);
        request.downloadHandler = new DownloadHandlerBuffer();
        request.SetRequestHeader("Content-Type", "application/json");

        yield return request.SendWebRequest();

        if (request.result != UnityWebRequest.Result.Success)
        {
            Debug.LogError(errorPrefix + request.error);
            Debug.LogError(request.downloadHandler.text);
            onFailure?.Invoke();
            yield break;
        }

        onSuccess?.Invoke(request.downloadHandler.text);
    }
}

[Serializable]
public class TwinRequest
{
    public object values;
}

[Serializable]
public class CycleTimeseriesResponse
{
    public int dataset;
    public int cycle_counter;
    public SignalCollection signals;
}

[Serializable]
public class SignalCollection
{
    public SignalPoint[] injection_flow;
    public SignalPoint[] injection_pressure;
    public SignalPoint[] cavity_pressure;
}

[Serializable]
public class SignalPoint
{
    public float time;
    public float value;
}

[Serializable]
public class SchemaResponse
{
    public string[] context_columns;
    public string[] controllable_parameters;
    public string[] dynamic_features;
    public System.Collections.Generic.Dictionary<string, float[]> setpoint_ranges;
}

[Serializable]
public class CycleSimulationResponse
{
    public int dataset;
    public int cycle_counter;
    public System.Collections.Generic.Dictionary<string, object> values;
    public PredictResponse prediction;
    public System.Collections.Generic.List<CycleSimulationFrame> frames;
}

[Serializable]
public class CycleSimulationFrame
{
    public float time;
    public float progress;
    public string phase;
    public System.Collections.Generic.Dictionary<string, float> instantaneous;
    public System.Collections.Generic.Dictionary<string, float> quality_predictions;
    public AnomalyInfo anomaly;
    public System.Collections.Generic.Dictionary<string, float> named_defect_risks;
    public System.Collections.Generic.List<DefectInfo> defects;
    public PredictionUncertainty prediction_uncertainty;
    public SafetyDecision safety_decision;
}

[Serializable]
public class AnomalyInfo
{
    public bool has_anomaly;
    public float risk_score;
}

[Serializable]
public class RecommendationResponse
{
    public PredictResponse prediction;
    public System.Collections.Generic.Dictionary<string, object> baseline;
    public System.Collections.Generic.Dictionary<string, object> best;
    public System.Collections.Generic.List<System.Collections.Generic.Dictionary<string, object>> candidates;
    public System.Collections.Generic.Dictionary<string, object> score_explanation;
}
