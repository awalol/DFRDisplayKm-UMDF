#include <Driver.h>
#include "DfrTransport.tmh"

NTSTATUS
DFRDisplaySendBufferSynchronously(
	_In_ PDEVICE_CONTEXT pDeviceContext,
	_In_ PVOID Buffer,
	_In_ ULONG BufferSize
)
{
	NTSTATUS Status = STATUS_SUCCESS;

	if (NULL == pDeviceContext || NULL == Buffer || 0 == BufferSize) {
		Status = STATUS_INVALID_PARAMETER;
		goto exit;
	}

	WDF_MEMORY_DESCRIPTOR BufferInDescriptor;
	ULONG PipeBytesTransferrred = 0;
	WDF_REQUEST_SEND_OPTIONS Options;
	WDF_REQUEST_SEND_OPTIONS_INIT(&Options, WDF_REQUEST_SEND_OPTION_TIMEOUT);
	WDF_REQUEST_SEND_OPTIONS_SET_TIMEOUT(&Options, WDF_REL_TIMEOUT_IN_MS(DFR_USB_TIMEOUT_MS));

	WDF_MEMORY_DESCRIPTOR_INIT_BUFFER(
		&BufferInDescriptor,
		Buffer,
		BufferSize
	);

	Status = WdfUsbTargetPipeWriteSynchronously(
		pDeviceContext->BulkPipeOut,
		NULL,
		&Options,
		&BufferInDescriptor,
		&PipeBytesTransferrred
	);
	if (NT_SUCCESS(Status) && PipeBytesTransferrred != BufferSize) {
		Status = STATUS_DEVICE_DATA_ERROR;
	}

exit:
	return Status;
}

NTSTATUS
DFRDisplayGetBufferSynchronously(
	_In_ PDEVICE_CONTEXT pDeviceContext,
	_In_ PVOID Buffer,
	_In_ ULONG BufferSize,
	_Out_ PULONG PipeBytesTransferrred
)
{
	NTSTATUS Status = STATUS_SUCCESS;
	if (PipeBytesTransferrred) {
		*PipeBytesTransferrred = 0;
	}

	if (NULL == pDeviceContext || NULL == Buffer || 0 == BufferSize) {
		Status = STATUS_INVALID_PARAMETER;
		goto exit;
	}

	WDF_MEMORY_DESCRIPTOR BufferDescriptor;
	ULONG Transferrred = 0;
	WDF_REQUEST_SEND_OPTIONS Options;
	WDF_REQUEST_SEND_OPTIONS_INIT(&Options, WDF_REQUEST_SEND_OPTION_TIMEOUT);
	WDF_REQUEST_SEND_OPTIONS_SET_TIMEOUT(&Options, WDF_REL_TIMEOUT_IN_MS(DFR_USB_TIMEOUT_MS));

	WDF_MEMORY_DESCRIPTOR_INIT_BUFFER(
		&BufferDescriptor,
		(PVOID)Buffer,
		BufferSize
	);

	Status = WdfUsbTargetPipeReadSynchronously(
		pDeviceContext->BulkPipeIn,
		NULL,
		&Options,
		&BufferDescriptor,
		&Transferrred
	);

	if (!NT_SUCCESS(Status)) {
		TraceEvents(
			TRACE_LEVEL_ERROR, TRACE_DRIVER,
			"%!FUNC! WdfUsbTargetPipeReadSynchronously with %!STATUS!",
			Status
		);
		goto exit;
	}

	if (NULL != PipeBytesTransferrred) {
		*PipeBytesTransferrred = Transferrred;
	}

exit:
	return Status;
}

NTSTATUS
DFRDisplaySendGenericRequestAndForget(
	_In_ PDEVICE_CONTEXT pDeviceContext,
	_In_ UINT32 RequestKey
)
{
	NTSTATUS Status = STATUS_SUCCESS;
	DFR_GENERIC_REQUEST DfrRequest;

	if (NULL == pDeviceContext) {
		Status = STATUS_INVALID_PARAMETER;
		goto exit;
	}

	DfrBuildGenericRequest(&DfrRequest, RequestKey);

	Status = DFRDisplaySendBufferSynchronously(
		pDeviceContext,
		&DfrRequest,
		sizeof(DfrRequest)
	);

	if (!NT_SUCCESS(Status)) {
		TraceEvents(
			TRACE_LEVEL_ERROR, TRACE_DRIVER,
			"%!FUNC! DFRDisplaySendBufferSynchronously with %!STATUS!",
			Status
		);
		goto exit;
	}

exit:
	return Status;
}
