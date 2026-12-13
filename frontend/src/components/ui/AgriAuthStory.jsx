import React from 'react';
import { Sprout } from 'lucide-react';

export default function AgriAuthStory() {
  return (
    <div className="agri-auth-story">
      <div>
        <div className="agri-auth-story-mark">
          <Sprout size={26} aria-hidden="true" /> SATY Smart Farm
        </div>
        <h1>Hiểu khu vườn. Chủ động chăm sóc.</h1>
        <p>
          Theo dõi dữ liệu nông trại, đối chiếu tri thức và quản lý hoạt động canh tác trong cùng một không gian.
        </p>
      </div>
      <Sprout className="agri-auth-botanical" aria-hidden="true" />
      <div className="agri-auth-story-footer">
        Smart Farm AIoT · Dữ liệu là căn cứ cho quyết định.
      </div>
    </div>
  );
}
