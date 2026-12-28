"""SageMaker Pipeline: prepare -> train -> evaluate -> gate -> register (or fail)."""
from sagemaker.inputs import TrainingInput
from sagemaker.model import Model
from sagemaker.model_metrics import MetricsSource, ModelMetrics
from sagemaker.processing import ProcessingInput, ProcessingOutput
from sagemaker.sklearn import SKLearn
from sagemaker.sklearn.processing import SKLearnProcessor
from sagemaker.workflow.condition_step import ConditionStep
from sagemaker.workflow.conditions import ConditionEquals
from sagemaker.workflow.fail_step import FailStep
from sagemaker.workflow.functions import Join, JsonGet
from sagemaker.workflow.model_step import ModelStep
from sagemaker.workflow.parameters import ParameterString
from sagemaker.workflow.pipeline import Pipeline
from sagemaker.workflow.properties import PropertyFile
from sagemaker.workflow.steps import ProcessingStep, TrainingStep

SKLEARN_VERSION = "1.2-1"
INSTANCE = "ml.t3.medium"  # preparation and evaluation
TRAINING_INSTANCE = "ml.t3.large"  # SageMaker has no ml.t3.medium training quota


def build_pipeline(session, role, bucket, project, git_sha="local"):
    data_uri = ParameterString("DataUri", default_value=f"s3://{bucket}/data/")
    config_uri = ParameterString("ConfigUri", default_value=f"s3://{bucket}/config/")
    corrupt = ParameterString("CorruptLabels", default_value="false", enum_values=["true", "false"])

    def processor(name):
        return SKLearnProcessor(
            framework_version=SKLEARN_VERSION, role=role, instance_type=INSTANCE, instance_count=1,
            base_job_name=f"{project}-{name}", sagemaker_session=session)

    prepare = ProcessingStep("PrepareData", step_args=processor("prepare").run(
        code="ml/prepare.py",
        inputs=[ProcessingInput(source=data_uri, destination="/opt/ml/processing/input")],
        outputs=[ProcessingOutput(output_name=n, source=f"/opt/ml/processing/{n}") for n in ("train", "test")],
    ))

    def prepared(name):
        return prepare.properties.ProcessingOutputConfig.Outputs[name].S3Output.S3Uri

    estimator = SKLearn(
        entry_point="train.py", source_dir="ml", framework_version=SKLEARN_VERSION, py_version="py3",
        instance_type=TRAINING_INSTANCE, instance_count=1, role=role, sagemaker_session=session,
        base_job_name=f"{project}-train", max_run=900, hyperparameters={"corrupt-labels": corrupt})
    train = TrainingStep("TrainModel", step_args=estimator.fit(
        {"train": TrainingInput(prepared("train"), content_type="text/csv")}))
    model_data = train.properties.ModelArtifacts.S3ModelArtifacts

    report = PropertyFile(name="EvaluationReport", output_name="evaluation", path="evaluation.json")
    evaluate = ProcessingStep("EvaluateModel", step_args=processor("evaluate").run(
        code="ml/evaluate.py",
        inputs=[
            ProcessingInput(source=model_data, destination="/opt/ml/processing/model"),
            ProcessingInput(source=prepared("test"), destination="/opt/ml/processing/test"),
            ProcessingInput(source=config_uri, destination="/opt/ml/processing/config"),
        ],
        outputs=[ProcessingOutput(output_name="evaluation", source="/opt/ml/processing/evaluation")],
    ), property_files=[report])

    model = Model(
        image_uri=estimator.training_image_uri(), model_data=model_data, role=role, sagemaker_session=session,
        env={"SAGEMAKER_PROGRAM": "inference.py", "SAGEMAKER_SUBMIT_DIRECTORY": "/opt/ml/model/code"})
    register = ModelStep("RegisterModel", step_args=model.register(
        content_types=["application/json"], response_types=["application/json"],
        inference_instances=["ml.t2.medium"],
        model_package_group_name=f"{project}-priority",
        approval_status="PendingManualApproval",
        customer_metadata_properties={"git_sha": git_sha},
        model_metrics=ModelMetrics(model_statistics=MetricsSource(
            s3_uri=Join(on="/", values=[
                evaluate.properties.ProcessingOutputConfig.Outputs["evaluation"].S3Output.S3Uri,
                "evaluation.json"]),
            content_type="application/json")),
    ))
    gate = ConditionStep(
        "EvaluationGate",
        conditions=[ConditionEquals(
            left=JsonGet(step_name=evaluate.name, property_file=report, json_path="gate.passed"), right=1)],
        if_steps=[register],
        else_steps=[FailStep("ModelRejected", error_message="Evaluation gate failed. Model was not registered.")],
    )
    return Pipeline(f"{project}-training", parameters=[data_uri, config_uri, corrupt],
                    steps=[prepare, train, evaluate, gate], sagemaker_session=session)
