/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { isEmpty } from "lodash-es";
import Link from "next/link";
import { useForm } from "react-hook-form";
// plane internal packages
import { API_BASE_URL } from "@plane/constants";
import { Button, getButtonStyling } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IFormattedInstanceConfiguration, TInstanceOidcAuthenticationConfigurationKeys } from "@plane/types";
// components
import { CodeBlock } from "@/components/common/code-block";
import { ConfirmDiscardModal } from "@/components/common/confirm-discard-modal";
import type { TControllerInputFormField } from "@/components/common/controller-input";
import { ControllerInput } from "@/components/common/controller-input";
import type { TCopyField } from "@/components/common/copy-field";
import { CopyField } from "@/components/common/copy-field";
// hooks
import { useInstance } from "@/hooks/store";

type Props = {
  config: IFormattedInstanceConfiguration;
};

type OidcConfigFormValues = Record<TInstanceOidcAuthenticationConfigurationKeys, string>;

export function InstanceOidcConfigForm(props: Props) {
  const { config } = props;
  // states
  const [isDiscardChangesModalOpen, setIsDiscardChangesModalOpen] = useState(false);
  // store hooks
  const { updateInstanceConfigurations } = useInstance();
  // form data
  const {
    handleSubmit,
    control,
    reset,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<OidcConfigFormValues>({
    defaultValues: {
      OIDC_URL_AUTHORIZE: config["OIDC_URL_AUTHORIZE"],
      OIDC_URL_TOKEN: config["OIDC_URL_TOKEN"],
      OIDC_URL_USERINFO: config["OIDC_URL_USERINFO"],
      OIDC_CLIENT_ID: config["OIDC_CLIENT_ID"],
      OIDC_CLIENT_SECRET: config["OIDC_CLIENT_SECRET"],
      OIDC_DISPLAY_NAME: config["OIDC_DISPLAY_NAME"] || "OIDC",
    },
  });

  const originURL = !isEmpty(API_BASE_URL) ? API_BASE_URL : typeof window !== "undefined" ? window.location.origin : "";

  const OIDC_FORM_FIELDS: TControllerInputFormField[] = [
    {
      key: "OIDC_URL_AUTHORIZE",
      type: "text",
      label: "Authorization URL",
      description: (
        <>
          The authorization endpoint from your IdP&apos;s <CodeBlock>.well-known/openid-configuration</CodeBlock>
        </>
      ),
      placeholder: "https://authentik.example.com/application/o/authorize/",
      error: Boolean(errors.OIDC_URL_AUTHORIZE),
      required: true,
    },
    {
      key: "OIDC_URL_TOKEN",
      type: "text",
      label: "Token URL",
      description: (
        <>
          The token endpoint from your IdP&apos;s <CodeBlock>.well-known/openid-configuration</CodeBlock>
        </>
      ),
      placeholder: "https://authentik.example.com/application/o/token/",
      error: Boolean(errors.OIDC_URL_TOKEN),
      required: true,
    },
    {
      key: "OIDC_URL_USERINFO",
      type: "text",
      label: "Userinfo URL",
      description: (
        <>
          The userinfo endpoint from your IdP&apos;s <CodeBlock>.well-known/openid-configuration</CodeBlock>
        </>
      ),
      placeholder: "https://authentik.example.com/application/o/userinfo/",
      error: Boolean(errors.OIDC_URL_USERINFO),
      required: true,
    },
    {
      key: "OIDC_CLIENT_ID",
      type: "text",
      label: "Client ID",
      description: "The OAuth2 client ID from your IdP application settings.",
      placeholder: "client_id",
      error: Boolean(errors.OIDC_CLIENT_ID),
      required: true,
    },
    {
      key: "OIDC_CLIENT_SECRET",
      type: "password",
      label: "Client Secret",
      description: "The OAuth2 client secret from your IdP application settings.",
      placeholder: "client_secret",
      error: Boolean(errors.OIDC_CLIENT_SECRET),
      required: true,
    },
    {
      key: "OIDC_DISPLAY_NAME",
      type: "text",
      label: "Display Name",
      description: 'Shown on the login button (e.g. "Authentik", "OIDC").',
      placeholder: "OIDC",
      error: Boolean(errors.OIDC_DISPLAY_NAME),
      required: false,
    },
  ];

  const OIDC_SERVICE_FIELD: TCopyField[] = [
    {
      key: "Callback_URL_App",
      label: "App Callback URL",
      url: `${originURL}/auth/oidc/callback/`,
      description: (
        <>
          Paste this into the <CodeBlock darkerShade>Redirect URI</CodeBlock> field of your IdP application.
        </>
      ),
    },
    {
      key: "Callback_URL_Space",
      label: "Space Callback URL",
      url: `${originURL}/auth/spaces/oidc/callback/`,
      description: (
        <>
          Paste this as a second <CodeBlock darkerShade>Redirect URI</CodeBlock> if you use public space links.
        </>
      ),
    },
  ];

  const onSubmit = async (formData: OidcConfigFormValues) => {
    const payload: Partial<OidcConfigFormValues> = { ...formData };

    try {
      const response = await updateInstanceConfigurations(payload);
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Done!",
        message: "Your OIDC authentication is configured. You should test it now.",
      });
      reset({
        OIDC_URL_AUTHORIZE: response.find((item) => item.key === "OIDC_URL_AUTHORIZE")?.value,
        OIDC_URL_TOKEN: response.find((item) => item.key === "OIDC_URL_TOKEN")?.value,
        OIDC_URL_USERINFO: response.find((item) => item.key === "OIDC_URL_USERINFO")?.value,
        OIDC_CLIENT_ID: response.find((item) => item.key === "OIDC_CLIENT_ID")?.value,
        OIDC_CLIENT_SECRET: response.find((item) => item.key === "OIDC_CLIENT_SECRET")?.value,
        OIDC_DISPLAY_NAME: response.find((item) => item.key === "OIDC_DISPLAY_NAME")?.value,
      });
    } catch (err) {
      console.error(err);
    }
  };

  const handleGoBack = (e: React.MouseEvent<HTMLAnchorElement, MouseEvent>) => {
    if (isDirty) {
      e.preventDefault();
      setIsDiscardChangesModalOpen(true);
    }
  };

  return (
    <>
      <ConfirmDiscardModal
        isOpen={isDiscardChangesModalOpen}
        onDiscardHref="/authentication"
        handleClose={() => setIsDiscardChangesModalOpen(false)}
      />
      <div className="flex flex-col gap-8">
        <div className="grid w-full grid-cols-2 gap-x-12 gap-y-8">
          <div className="col-span-2 flex flex-col gap-y-4 pt-1 md:col-span-1">
            <div className="pt-2.5 text-18 font-medium">IdP-provided details for Plane</div>
            {OIDC_FORM_FIELDS.map((field) => (
              <ControllerInput
                key={field.key}
                control={control}
                type={field.type}
                name={field.key}
                label={field.label}
                description={field.description}
                placeholder={field.placeholder}
                error={field.error}
                required={field.required}
              />
            ))}
            <div className="flex flex-col gap-1 pt-4">
              <div className="flex items-center gap-4">
                <Button
                  variant="primary"
                  size="lg"
                  onClick={(e) => void handleSubmit(onSubmit)(e)}
                  loading={isSubmitting}
                  disabled={!isDirty}
                >
                  {isSubmitting ? "Saving" : "Save changes"}
                </Button>
                <Link href="/authentication" className={getButtonStyling("secondary", "lg")} onClick={handleGoBack}>
                  Go back
                </Link>
              </div>
            </div>
          </div>
          <div className="col-span-2 md:col-span-1">
            <div className="flex flex-col gap-y-4 rounded-lg bg-layer-3 px-6 pt-1.5 pb-4">
              <div className="pt-2 text-18 font-medium">Plane-provided details for your IdP</div>
              {OIDC_SERVICE_FIELD.map((field) => (
                <CopyField key={field.key} label={field.label} url={field.url} description={field.description} />
              ))}
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
